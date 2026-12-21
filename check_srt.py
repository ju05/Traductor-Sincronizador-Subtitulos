#!/usr/bin/env python3
"""Check an .srt file for format, timing and overlap problems.

Usage:
    python3 check_srt.py [--rules rules.json] file.srt [file2.srt ...]

Exit code: 0 = no problems, 1 = problems found, 2 = file or rules not readable.
Files are only read, never modified.
"""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

DEFAULT_RULES = Path(__file__).resolve().parent / "config" / "rules.example.json"
TIMECODE = re.compile(
    r"^(\d{2,}):([0-5]\d):([0-5]\d),(\d{3}) --> (\d{2,}):([0-5]\d):([0-5]\d),(\d{3})$"
)
RLM = "\u200f"


def to_ms(h, m, s, ms):
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def visible(text):
    """Text without invisible format characters such as RLM."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def check(text, rules):
    """Return a list of (line number, message) for every problem in the SRT text."""
    problems = []
    lines = text.splitlines()
    blocks, current = [], []
    for number, line in enumerate(lines, 1):
        if line.strip():
            current.append((number, line))
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    if not blocks:
        return [(1, "file has no subtitles")]

    previous_end = None
    for expected, block in enumerate(blocks, 1):
        first = block[0][0]

        def report(message, line=first):
            problems.append((line, "subtitle %d: %s" % (expected, message)))

        if block[0][1].strip() != str(expected):
            report("expected number %d, found %r" % (expected, block[0][1].strip()))
        match = TIMECODE.match(block[1][1].strip()) if len(block) > 1 else None
        if not match:
            report("missing or invalid timecode", block[1][0] if len(block) > 1 else first)
            continue

        time_line = block[1][0]
        start, end = to_ms(*match.groups()[:4]), to_ms(*match.groups()[4:])
        duration = end - start
        if duration <= 0:
            report("end time is not after start time", time_line)
        elif duration < round(rules["min_duration_s"] * 1000):
            report("too short (%.3f s)" % (duration / 1000), time_line)
        elif duration > round(rules["max_duration_s"] * 1000):
            report("too long (%.3f s)" % (duration / 1000), time_line)

        if previous_end is not None:
            gap = start - previous_end
            if gap < 0:
                report("overlaps an earlier subtitle by %.3f s" % (-gap / 1000), time_line)
            elif gap < round(rules["min_gap_s"] * 1000):
                report("gap too small (%.3f s)" % (gap / 1000), time_line)
        previous_end = end if previous_end is None else max(previous_end, end)

        body = block[2:]
        if not body:
            report("has no text", time_line)
            continue
        if len(body) > rules["max_lines"]:
            report("has %d lines" % len(body))
        total = 0
        for number, line in body:
            length = len(visible(line).strip())
            total += length
            if length > rules["max_chars_per_line"]:
                report("line has %d characters" % length, number)
            marks = rules["direction_marks"]
            if marks == "require" and not (line.startswith(RLM) and line.endswith(RLM)):
                report("line is not wrapped in RLM marks", number)
            elif marks == "forbid" and visible(line) != line:
                report("line contains invisible format characters", number)
        if duration > 0 and total / (duration / 1000) > rules["max_chars_per_second"]:
            report("reading speed too high (%.1f characters/s)" % (total / (duration / 1000)),
                   time_line)
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check SRT format, timing and overlaps.")
    parser.add_argument("files", nargs="+")
    parser.add_argument("--rules", default=DEFAULT_RULES)
    args = parser.parse_args(argv)
    try:
        rules = json.loads(Path(args.rules).read_text(encoding="utf-8"))["srt"]
    except (OSError, ValueError, KeyError) as error:
        print("Cannot read rules %s: %s" % (args.rules, error), file=sys.stderr)
        return 2

    status = 0
    for name in args.files:
        try:
            text = Path(name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            print("%s: cannot read as UTF-8: %s" % (name, error), file=sys.stderr)
            status = 2
            continue
        problems = check(text, rules)
        for line, message in problems:
            print("%s:%d: %s" % (name, line, message))
        print("%s: %s" % (name, "%d problem(s)" % len(problems) if problems else "OK"))
        if problems:
            status = max(status, 1)
    return status


if __name__ == "__main__":
    sys.exit(main())
