#!/usr/bin/env python3
"""Join word times and Hebrew text into an .srt file.

Usage:
    python3 build_srt.py palabras.json dialogos_es.txt dialogos_he.txt output.srt

Spanish block 7 and Hebrew block 7 are the same subtitle. The times come from the
Spanish words, because those are the ones in the audio:

    1. Match the words of the script with the words the recogniser heard.
    2. Estimate the time of any word it missed from the words around it.
    3. Show each Hebrew block from its first Spanish word until just after its last.

Every block is kept. The ones with estimated times are listed for a person to check.
"""

import argparse
import json
import sys
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from align_words import words_of
from check_srt import DEFAULT_RULES
from revision_lexica import leer_bloques

HOLD = 0.5         # seconds a subtitle stays after its last word, if there is room
MIN_VISIBLE = 0.2  # seconds; only keeps the file valid, check_srt.py reports it as short


def time_script(script, heard):
    """Return (starts, ends, measured): one value for each word of the script."""
    matcher = SequenceMatcher(None, script, [w["word"] for w in heard], autojunk=False)
    pairs = [(m.a + i, m.b + i) for m in matcher.get_matching_blocks() for i in range(m.size)]
    if not pairs:
        raise ValueError("no word of the script was found in the audio")
    known = [a for a, _ in pairs]
    everything = range(len(script))
    # np.interp keeps the measured times and draws a straight line between them.
    starts = np.interp(everything, known, [heard[b]["start"] for _, b in pairs])
    ends = np.interp(everything, known, [heard[b]["end"] for _, b in pairs])
    measured = np.isin(everything, known)
    return starts.tolist(), ends.tolist(), measured.tolist()


def time_blocks(spanish, heard):
    """Return one (start, end, reliable) for each Spanish block.

    A block is reliable when its first and last words were both heard."""
    block_words = [words_of(block) for block in spanish]
    for number, words in enumerate(block_words, 1):
        if not words:
            raise ValueError("Spanish block %d has no words" % number)
    starts, ends, measured = time_script(sum(block_words, []), heard)
    blocks, first = [], 0
    for words in block_words:
        last = first + len(words) - 1
        blocks.append((starts[first], ends[last], measured[first] and measured[last]))
        first = last + 1
    return blocks


def fit_times(blocks, hebrew, rules):
    """Turn speech times into display times that follow the rules."""
    times, previous_end = [], None
    for i, (speech_start, speech_end, _) in enumerate(blocks):
        start = speech_start
        if previous_end is not None:
            start = max(start, previous_end + rules["min_gap_s"])
        characters = len(hebrew[i].replace("\n", ""))
        reading_time = max(rules["min_duration_s"], characters / rules["max_chars_per_second"])
        end = max(speech_end + HOLD, start + reading_time)
        end = min(end, start + rules["max_duration_s"])
        if i + 1 < len(blocks):  # never cover the next subtitle
            end = min(end, blocks[i + 1][0] - rules["min_gap_s"])
        end = max(end, start + MIN_VISIBLE)
        times.append((start, end))
        previous_end = end
    return times


def timecode(seconds):
    ms = round(seconds * 1000)
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def to_srt(times, hebrew):
    return "\n".join("%d\n%s --> %s\n%s\n" % (n, timecode(start), timecode(end), text)
                     for n, ((start, end), text) in enumerate(zip(times, hebrew), 1))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build an SRT from word times and Hebrew text.")
    parser.add_argument("words", help="JSON from align_words.py")
    parser.add_argument("spanish")
    parser.add_argument("hebrew")
    parser.add_argument("output")
    parser.add_argument("--rules", default=DEFAULT_RULES)
    args = parser.parse_args(argv)

    heard = json.loads(Path(args.words).read_text(encoding="utf-8"))["words"]
    rules = json.loads(Path(args.rules).read_text(encoding="utf-8"))["srt"]
    spanish, hebrew = leer_bloques(args.spanish), leer_bloques(args.hebrew)
    if len(spanish) != len(hebrew):
        sys.exit("ERROR: %d Spanish blocks but %d Hebrew blocks" % (len(spanish), len(hebrew)))
    try:
        blocks = time_blocks(spanish, heard)
    except ValueError as error:
        sys.exit("ERROR: %s" % error)
    times = fit_times(blocks, hebrew, rules)
    Path(args.output).write_text(to_srt(times, hebrew), encoding="utf-8")

    to_check = 0
    for n, ((_, speech_end, reliable), (_, end)) in enumerate(zip(blocks, times), 1):
        if not reliable:
            print("subtitle %d: estimated time, check it" % n)
        if speech_end - end > 0.1:
            print("subtitle %d: ends %.1f s before the speech does" % (n, speech_end - end))
        to_check += not reliable or speech_end - end > 0.1
    print("%s: %d subtitles, %d to check" % (args.output, len(times), to_check))


if __name__ == "__main__":
    main()
