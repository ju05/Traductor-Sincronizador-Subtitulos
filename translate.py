#!/usr/bin/env python3
"""Draft a Hebrew translation of Spanish dialogue with the Claude API.

Usage:
    python3 translate.py dialogos_es.txt dialogos_he.txt [--notes notes.txt]

Writes one Hebrew block for each Spanish block, in the same order. The result is
a DRAFT: a person who knows both languages has to review it.

This sends the Spanish text and the notes to Anthropic, and it costs money. It
needs your own API key in the ANTHROPIC_API_KEY environment variable.

Progress is saved after every batch. If it stops, run the same command again and
it continues after the last saved block.
"""

import argparse
import json
import os
import sys
from pathlib import Path

import anthropic
from pydantic import BaseModel

from revision_lexica import REGLAS_POR_DEFECTO, cargar_reglas, leer_bloques

MODEL = "claude-opus-5-6"
BATCH = 40    # blocks per request
CONTEXT = 10  # earlier blocks sent again, so that names and tone stay consistent

INSTRUCTIONS = """\
You translate Spanish television dialogue into Hebrew subtitles.

- Translate what the speaker means, not word for word. Write what an Israeli
  would naturally say in that situation.
- Keep the register: slang stays informal, formal speech stays formal.
- Be shorter than the Spanish. Drop filler words that add no meaning.
- Choose grammatical gender from the context and the notes.
- Return exactly one translation per numbered block, with the same number. Never
  merge, split or skip blocks, even when a sentence continues in the next one.
- Use at most {max_lines} lines per block and {max_chars} characters per line.
- Write plain text, without direction marks or explanations.
"""


class Subtitle(BaseModel):
    number: int
    hebrew: str


class Translation(BaseModel):
    subtitles: list[Subtitle]


def build_system(max_chars, notes=""):
    text = INSTRUCTIONS.format(max_lines=2, max_chars=max_chars)
    if notes:
        text += "\nNotes about this programme (characters, glossary, style):\n" + notes
    return text


def build_message(spanish, hebrew, first, last):
    """Request for blocks first..last-1 (counted from 0), with some earlier ones."""
    earlier = [{"number": i + 1, "spanish": spanish[i], "hebrew": hebrew[i]}
               for i in range(max(0, first - CONTEXT), first)]
    pending = [{"number": i + 1, "spanish": spanish[i]} for i in range(first, last)]
    return ("Already translated, for context only:\n%s\n\nTranslate these blocks:\n%s"
            % (json.dumps(earlier, ensure_ascii=False, indent=1),
               json.dumps(pending, ensure_ascii=False, indent=1)))


def translate_batch(client, system, message):
    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": message}],
        output_config={"effort": "medium"},
        output_format=Translation,
        # If a safety filter declines the text, Anthropic retries it on another model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise ValueError("no usable answer (stop reason: %s)" % response.stop_reason)
    return response.parsed_output.subtitles


def check_batch(subtitles, first, last):
    """Return the Hebrew texts, or raise ValueError if any block is missing or extra."""
    numbers = [s.number for s in subtitles]
    if numbers != list(range(first + 1, last + 1)):
        raise ValueError("asked for blocks %d-%d, got %s" % (first + 1, last, numbers))
    texts = []
    for subtitle in subtitles:
        # A blank line would split the block in two, so empty lines are removed.
        lines = [line.strip() for line in subtitle.hebrew.splitlines() if line.strip()]
        if not lines:
            raise ValueError("block %d came back empty" % subtitle.number)
        texts.append("\n".join(lines))
    return texts


def main(argv=None):
    parser = argparse.ArgumentParser(description="Draft Hebrew subtitles with the Claude API.")
    parser.add_argument("spanish", help="Spanish blocks, separated by blank lines")
    parser.add_argument("hebrew", help="file to write, or to continue")
    parser.add_argument("--notes", help="text file with characters, glossary and style")
    parser.add_argument("--rules", default=REGLAS_POR_DEFECTO)
    args = parser.parse_args(argv)

    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ERROR: set ANTHROPIC_API_KEY to your own Anthropic API key (see README.md)")
    spanish = leer_bloques(args.spanish)
    output = Path(args.hebrew)
    hebrew = leer_bloques(output) if output.exists() else []
    if len(hebrew) > len(spanish):
        sys.exit("ERROR: %s has more blocks than %s" % (args.hebrew, args.spanish))
    if hebrew:
        print("Keeping the %d blocks already in %s" % (len(hebrew), args.hebrew))
    notes = Path(args.notes).read_text(encoding="utf-8") if args.notes else ""
    system = build_system(cargar_reglas(args.rules)["max_chars_per_line"], notes)

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    while len(hebrew) < len(spanish):
        first, last = len(hebrew), min(len(hebrew) + BATCH, len(spanish))
        message = build_message(spanish, hebrew, first, last)
        try:
            hebrew += check_batch(translate_batch(client, system, message), first, last)
        except anthropic.AuthenticationError:
            sys.exit("ERROR: the API key was rejected. Check ANTHROPIC_API_KEY.")
        except (anthropic.APIError, ValueError) as error:
            sys.exit("ERROR in blocks %d-%d: %s\nEarlier blocks are saved. Run the same "
                     "command to continue." % (first + 1, last, error))
        output.write_text("\n\n".join(hebrew) + "\n", encoding="utf-8")
        print("%d of %d blocks translated" % (len(hebrew), len(spanish)))
    print("Draft ready for human review: %s" % args.hebrew)


if __name__ == "__main__":
    main()
