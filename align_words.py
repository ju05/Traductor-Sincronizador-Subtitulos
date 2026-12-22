#!/usr/bin/env python3
"""Find when each word of a known Spanish script is said in the audio.

Usage:
    python3 align_words.py audio.wav dialogos_es.txt palabras.json

The recogniser is limited to the words of the script, so it does not have to
guess WHAT is said, only WHEN. This is not a phoneme-level forced aligner: it is
speech recognition with a very small vocabulary.

It needs a Vosk model that accepts a word list. The small Spanish model does.
The large one used by transcribir_local.py does not.

Output: {"words": [{"word", "start", "end", "conf"}, ...]}, in seconds.
"""

import argparse
import json
import re
import sys
import wave
from pathlib import Path

from revision_lexica import leer_bloques

DEFAULT_MODEL = Path(__file__).resolve().parent / "vosk-model-small-es-0.42"
UNKNOWN = "[unk]"  # Vosk's label for sound that matches no word in the list


def words_of(text):
    """Lowercase words of a text, without punctuation or digits."""
    return re.findall(r"[^\W\d_]+", text.lower())


def recognise(audio, model, phrases):
    """Return the words heard in an open WAV file, limited to the given phrases."""
    from vosk import KaldiRecognizer

    grammar = json.dumps(phrases + [UNKNOWN], ensure_ascii=False)
    recogniser = KaldiRecognizer(model, audio.getframerate(), grammar)
    recogniser.SetWords(True)
    words = []
    while data := audio.readframes(4000):
        if recogniser.AcceptWaveform(data):
            words += json.loads(recogniser.Result()).get("result", [])
    words += json.loads(recogniser.FinalResult()).get("result", [])
    return [w for w in words if w["word"] != UNKNOWN]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Time the words of a Spanish script.")
    parser.add_argument("audio", help="16-bit mono WAV")
    parser.add_argument("spanish", help="Spanish blocks, separated by blank lines")
    parser.add_argument("output", help="JSON file to write")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    args = parser.parse_args(argv)

    if not args.model.is_dir():
        sys.exit("ERROR: model folder not found: %s (see README.md)" % args.model)
    if not (args.model / "graph" / "Gr.fst").exists():
        # Vosk would ignore the word list without an error, and transcribe freely.
        sys.exit("ERROR: this model does not accept a word list: %s" % args.model)
    phrases = [" ".join(words_of(block)) for block in leer_bloques(args.spanish)]
    phrases = [phrase for phrase in phrases if phrase]
    if not phrases:
        sys.exit("ERROR: no words in %s" % args.spanish)

    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    model = Model(str(args.model))
    script = " ".join(phrases).split()
    missing = sorted(w for w in set(script) if model.vosk_model_find_word(w) < 0)
    if missing:
        print("Not in the model's vocabulary, so they can't be timed: %s" % ", ".join(missing))

    with wave.open(args.audio, "rb") as audio:
        if audio.getnchannels() != 1 or audio.getsampwidth() != 2:
            sys.exit("ERROR: the audio must be 16-bit mono: %s" % args.audio)
        words = recognise(audio, model, phrases)
    Path(args.output).write_text(
        json.dumps({"words": words}, ensure_ascii=False), encoding="utf-8")
    print("%d words heard, %d in the script: %s" % (len(words), len(script), args.output))


if __name__ == "__main__":
    main()
