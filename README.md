# TSS: Spanish-to-Hebrew subtitle preparation and checks

Small Python command-line tools for the measurable parts of Spanish-to-Hebrew subtitling: getting word timings from the audio, finding where people speak, and checking the text and the final `.srt` file.

The code was extracted and cleaned from a private subtitling workflow. This repository contains no client material. The sample uses a public NASA video (see [Video credit](#video-credit)).

## The problem

Subtitling a Spanish programme in Hebrew has several error-prone steps:

- **Timing.** Subtitles must follow the Spanish speech, without overlapping or flashing by.
- **Text limits.** Lines must stay short enough to read, and the translation must keep the same block structure as the original.
- **Direction.** Hebrew is written right to left. In a player that uses a left-to-right base direction, final punctuation can jump to the wrong end of the line.

These tools give the timing data an editor needs and make the checks repeatable.

## How it works

```mermaid
flowchart TD
    V[Episode video] -->|ffmpeg or afconvert| A[16 kHz mono WAV]
    A -->|transcribir_local.py + Vosk| W[Word timings, JSON]
    A -->|voz.py| S[Speech segments, JSON]
    ES[Spanish dialogue] --> M
    W --> M
    S --> M
    M[/Translation and SRT assembly<br>not included in this repository/]
    M --> HE[Hebrew text]
    ES --> L
    HE -->|revision_lexica.py| L[Text report]
    M --> SRT[Hebrew SRT]
    SRT -->|fix_rtl.py| F[SRT with direction marks]
    F -->|check_srt.py| Q[Format, timing and overlap report]
```

| File | What it does |
|---|---|
| `transcribir_local.py` | Extracts the audio from the largest video in a folder and transcribes it with Vosk. Saves progress every 300 seconds, so it can resume. |
| `voz.py` | Marks speech at 10 ms resolution, using the energy in the 300–3400 Hz band and a moving-median threshold. |
| `revision_lexica.py` | Compares Spanish and Hebrew text: block count, word ratio, line length, punctuation, repetitions and configurable phrases. |
| `fix_rtl.py` | Wraps each text line in RLM marks (`U+200F`). Running it twice gives the same result. |
| `check_srt.py` | Checks numbering, timecodes, overlaps, gaps, duration, reading speed, line limits and direction marks. |

`check_srt.py` prints in English. The other tools print in Spanish, the working language of the original project.

## Tech stack

Python, [Vosk](https://alphacephei.com/vosk/models) speech recognition, ffmpeg, NumPy and pytest.

## Installation

You need Python 3.10 or later and ffmpeg. On macOS, the built-in `afconvert` is used if ffmpeg is missing.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

For transcription, download [vosk-model-es-0.42.zip](https://alphacephei.com/vosk/models/vosk-model-es-0.42.zip) (1.4 GB) into this folder. The script unpacks it on the first run and asks for at least 3 GB of free disk space. The other tools don't need the model.

No API keys or environment variables are needed.

## Usage

```bash
# 1. Transcribe: copy the demo, or your own video, into an episode folder
mkdir -p episodes/demo
cp sample/demo_he.mp4 episodes/demo/
python3 transcribir_local.py episodes/demo

# 2. Find speech segments
python3 voz.py episodes/demo/trabajo/audio.wav episodes/demo/trabajo/actividad_voz.json

# 3. Compare the Spanish and Hebrew text
python3 revision_lexica.py sample/dialogos_es.txt sample/dialogos_he.txt

# 4. Add direction marks (edits the file), or only check them
python3 fix_rtl.py my_subtitles.srt
python3 fix_rtl.py --check my_subtitles.srt

# 5. Check the final file
python3 check_srt.py my_subtitles.srt
```

Limits and phrases live in `config/rules.example.json`. The values are illustrative, not a standard. Copy the file, set your own, and pass it with `--rules my_rules.json` to `revision_lexica.py` or `check_srt.py`.

`check_srt.py` and `fix_rtl.py --check` return exit code 1 when they find a problem, so they can block a delivery script. `revision_lexica.py` is a report for a human reviewer and does not fail on findings.

## Example

Watch [`sample/demo_he.mp4`](sample/demo_he.mp4): 34 seconds of a NASA video in Spanish, with the sample Hebrew subtitles burned in.

How it was made:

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

### Video credit

Source: NASA, [¿Qué es un eclipse solar?](https://plus.nasa.gov/video/que-es-un-eclipse-solar) The clip was shortened, cropped and subtitled in Hebrew for this repository. NASA did not take part in this project and does not endorse it. The video is not covered by this repository's software license. See [NASA's media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/).

## Tests

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pytest
```

The tests cover timing, overlaps, format, direction marks, the text report and speech detection on generated tones. They don't run the speech model.

## Limitations

- Translation, alignment of the script to the audio, and SRT assembly are not included.
- Speech recognition uses Vosk. WhisperX is not used.
- Audio is transcribed in 300-second pieces, so a word on a boundary can be cut.
- `voz.py` uses hand-tuned thresholds and loads the whole audio file into memory. Check its output on your own material.
- `revision_lexica.py` matches text. It can't judge meaning, tone or grammar.
- Subtitles still need a visual check in a video player.

## License

The code is available under the [MIT License](LICENSE). The NASA video in `sample/` is not covered by it (see [Video credit](#video-credit)).
