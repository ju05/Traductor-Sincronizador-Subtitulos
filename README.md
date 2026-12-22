# TSS: Spanish-to-Hebrew subtitles

Small Python command-line tools that take a Spanish video and its script to a Hebrew `.srt` file: word timings, a draft translation, subtitle assembly and checks. A person reviews the translation and the final result.

The transcription, voice detection and checking tools were extracted and cleaned from a private subtitling workflow. In that workflow, Claude translated through chat commands and a professional reviewer corrected the drafts. `align_words.py`, `translate.py` and `build_srt.py` were written later, for this repository, to make those steps reproducible as code. They are not the code that produced past episodes.

This repository contains no client material. The sample uses a public NASA video (see [Video credit](#video-credit)).

## The problem

Subtitling a Spanish programme in Hebrew has several error-prone steps:

- **Timing.** Subtitles must follow the Spanish speech, without overlapping or flashing by.
- **Text limits.** Lines must stay short enough to read, and the translation must keep the same block structure as the original.
- **Direction.** Hebrew is written right to left. In a player that uses a left-to-right base direction, final punctuation can jump to the wrong end of the line.

These tools automate the timing and the first draft, and make the checks repeatable.

## How it works

```mermaid
flowchart TD
    V[Episode video] -->|ffmpeg or afconvert| A[16 kHz mono WAV]
    A -->|transcribir_local.py| T[Raw transcript]
    T -->|corrected by a person| ES[Spanish dialogue in blocks]
    ES -->|translate.py + Claude API| D[Hebrew draft]
    D -->|reviewed by a person| HE[Hebrew text]
    HE -->|revision_lexica.py| L[Text report]
    A -->|align_words.py| W[Time of each Spanish word]
    ES --> W
    W -->|build_srt.py| SRT[Hebrew SRT]
    HE --> SRT
    SRT -->|fix_rtl.py| F[SRT with direction marks]
    F -->|check_srt.py| Q[Format, timing and overlap report]
```

If you already have the Spanish script, skip the transcription. `voz.py` is a separate aid: its speech segments help a person to check doubtful times.

| File | What it does |
|---|---|
| `transcribir_local.py` | Extracts the audio from the largest video in a folder and transcribes it with Vosk. Saves progress every 300 seconds, so it can resume. |
| `align_words.py` | Finds when each word of the script is said. Vosk may only recognise words from the script, so it decides when they were said, not what was said. |
| `translate.py` | Drafts the Hebrew with the Claude API, one block for each Spanish block. Saves after every batch, so it can resume. |
| `build_srt.py` | Gives each Hebrew block the time of its Spanish block, applies the duration and gap rules, and lists the subtitles with estimated times. |
| `voz.py` | Marks speech at 10 ms resolution, using the energy in the 300–3400 Hz band and a moving-median threshold. |
| `revision_lexica.py` | Compares Spanish and Hebrew text: block count, word ratio, line length, punctuation, repetitions and configurable phrases. |
| `fix_rtl.py` | Wraps each text line in RLM marks (`U+200F`). Running it twice gives the same result. |
| `check_srt.py` | Checks numbering, timecodes, overlaps, gaps, duration, reading speed, line limits and direction marks. |

The newer tools and `check_srt.py` print in English. The others print in Spanish, the working language of the original project.

## Tech stack

Python, [Vosk](https://alphacephei.com/vosk/models) speech recognition, the [Claude API](https://platform.claude.com/docs/en/home), ffmpeg, NumPy and pytest.

## Installation

You need Python 3.10 or later and ffmpeg. On macOS, the built-in `afconvert` is used if ffmpeg is missing.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

The speech tools need a Vosk model, downloaded into this folder:

| Tool | Model | Why |
|---|---|---|
| `transcribir_local.py` | [vosk-model-es-0.42.zip](https://alphacephei.com/vosk/models/vosk-model-es-0.42.zip) (1.4 GB) | More accurate when the text is unknown. The script unpacks it and asks for at least 3 GB of free disk space. |
| `align_words.py` | [vosk-model-small-es-0.42.zip](https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip) (39 MB) | Accepts a word list, which the large model doesn't. Unpack it with `unzip`. |

Only `translate.py` needs an API key: your own, from the [Claude Console](https://platform.claude.com/). Each run costs money and sends the Spanish text and your notes to Anthropic. Never write the key in a file of this repository.

```bash
export ANTHROPIC_API_KEY="your-key"
```

## Usage

```bash
# 1. Copy the demo, or your own video, into an episode folder and extract the audio
mkdir -p episodes/demo/trabajo
cp sample/demo_he.mp4 episodes/demo/
ffmpeg -i episodes/demo/demo_he.mp4 -vn -ar 16000 -ac 1 episodes/demo/trabajo/audio.wav

# 2. Only without a script: transcribe, then correct the text by hand.
#    Save it as blocks separated by blank lines, one block per subtitle.
python3 transcribir_local.py episodes/demo

# 3. Draft the Hebrew (paid API call), then have a person review it
python3 translate.py sample/dialogos_es.txt episodes/demo/dialogos_he.txt
python3 revision_lexica.py sample/dialogos_es.txt episodes/demo/dialogos_he.txt

# 4. Time the Spanish words and build the SRT
python3 align_words.py episodes/demo/trabajo/audio.wav sample/dialogos_es.txt episodes/demo/trabajo/palabras.json
python3 build_srt.py episodes/demo/trabajo/palabras.json sample/dialogos_es.txt episodes/demo/dialogos_he.txt episodes/demo/subtitulos_he.srt

# 5. Add direction marks (edits the file), then check the result
python3 fix_rtl.py episodes/demo/subtitulos_he.srt
python3 check_srt.py episodes/demo/subtitulos_he.srt

# Optional: speech segments, to check doubtful times by hand
python3 voz.py episodes/demo/trabajo/audio.wav episodes/demo/trabajo/actividad_voz.json
```

To try steps 4 and 5 without an API key, use the reviewed sample `sample/dialogos_he.txt` as the Hebrew text.

`translate.py` also accepts `--notes notes.txt`: a plain text file with characters, glossary and style. Delete the Hebrew file to translate again from the start.

Limits and phrases live in `config/rules.example.json`. The values are illustrative, not a standard. Copy the file, set your own, and pass it with `--rules my_rules.json` to `translate.py`, `build_srt.py`, `revision_lexica.py` or `check_srt.py`.

`check_srt.py` and `fix_rtl.py --check` return exit code 1 when they find a problem, so they can block a delivery script. `revision_lexica.py` is a report for a human reviewer and does not fail on findings.

## Example

Watch [`sample/demo_he.mp4`](sample/demo_he.mp4): 34 seconds of a NASA video in Spanish, with the sample Hebrew subtitles burned in.

How it was made, before `align_words.py`, `translate.py` and `build_srt.py` existed:

1. `transcribir_local.py` transcribed the clip with `vosk-model-es-0.42`, using a copy of the model without its optional `rescore` and `rnnlm` folders to save memory.
2. The Spanish text was corrected and punctuated, and the Hebrew was written, outside these tools.
3. Each subtitle starts at the first word's measured time. It ends up to 0.5 seconds after the last word. These times were put into the `.srt` file outside these tools.
4. `fix_rtl.py`, `revision_lexica.py` and `check_srt.py` were run on the result. ffmpeg burned in the subtitles.

Start of `transcripcion_vosk.json` (times in seconds, rounded):

```json
{"words": [{"conf": 1.0, "end": 0.87, "start": 0.57, "word": "es"},
           {"conf": 0.935539, "end": 1.68, "start": 0.87, "word": "mediodía"}]}
```

Corrected Spanish, from `sample/dialogos_es.txt`:

```text
Es mediodía.

¿Por qué está oscureciendo?
```

Hebrew subtitles, from `sample/subtitulos_he.srt`:

```text
1
00:00:00,570 --> 00:00:01,990
עכשיו צהריים.

2
00:00:02,070 --> 00:00:04,100
למה נהיה חשוך?
```

`check_srt.py` on that file:

```text
sample/subtitulos_he.srt: OK
```

The same file with the first subtitle ending too late:

```text
broken.srt:6: subtitle 2: overlaps an earlier subtitle by 0.200 s
broken.srt: 1 problem(s)
```

The newer `align_words.py` and `build_srt.py`, run on the same clip and the same reviewed text, heard all 63 words of the script. Every subtitle started within 0.3 seconds of the published sample, and `check_srt.py` found no problems. This is one short, clearly narrated clip, not a general accuracy figure.

### Video credit

Source: NASA, [¿Qué es un eclipse solar?](https://plus.nasa.gov/video/que-es-un-eclipse-solar) The clip was shortened, cropped and subtitled in Hebrew for this repository. NASA did not take part in this project and does not endorse it. The video is not covered by this repository's software license. See [NASA's media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/).

## Tests

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pytest
```

The tests cover timing, overlaps, format, direction marks, the text report and speech detection on generated tones, matching words to blocks, and translation batches with a fake client. They don't run the speech models or call the Claude API.

## Limitations

- The translation is a draft. Idioms, humour, tone and grammatical gender need a human reviewer.
- `align_words.py` is speech recognition with a small word list, not a phoneme-level aligner. Improvised or overlapping speech, and words missing from the model, get estimated times.
- One Spanish block becomes one subtitle. The tools don't split long blocks or merge short ones.
- Speech recognition uses Vosk. WhisperX is not used.
- Audio is transcribed in 300-second pieces, so a word on a boundary can be cut.
- `voz.py` uses hand-tuned thresholds and loads the whole audio file into memory. Check its output on your own material.
- `revision_lexica.py` matches text. It can't judge meaning, tone or grammar.
- Subtitles still need a visual check in a video player.

## License

The code is available under the [MIT License](LICENSE). The NASA video in `sample/` is not covered by it (see [Video credit](#video-credit)).
