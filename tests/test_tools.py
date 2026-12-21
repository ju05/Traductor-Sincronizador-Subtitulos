import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fix_rtl  # noqa: E402
import revision_lexica  # noqa: E402
import voz  # noqa: E402

R = "\u200f"


def write_wav(path, samples, channels=1):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(channels)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(samples.astype(np.int16).tobytes())


def test_fix_rtl_changes_only_text_lines_and_is_idempotent(tmp_path):
    path = tmp_path / "a.srt"
    path.write_text("1\n00:00:01,000 --> 00:00:02,000\nשלום.\n", encoding="utf-8")
    assert fix_rtl.procesar(str(path), solo_check=True) == (1, 1)
    assert R not in path.read_text(encoding="utf-8")
    fix_rtl.procesar(str(path))
    fixed = path.read_text(encoding="utf-8")
    assert fixed == f"1\n00:00:01,000 --> 00:00:02,000\n{R}שלום.{R}\n"
    assert fix_rtl.procesar(str(path)) == (1, 0)
    assert path.read_text(encoding="utf-8") == fixed


def test_voice_detection_finds_two_bursts_in_the_voice_band(tmp_path):
    t = np.arange(16000 * 6) / 16000
    active = ((t > 1) & (t < 2)) | ((t > 4) & (t < 5))
    noise = np.random.default_rng(0).normal(0, 5, len(t))
    path = tmp_path / "a.wav"
    write_wav(path, np.sin(2 * np.pi * 1000 * t) * 8000 * active + noise)
    _, segments = voz.actividad(str(path))
    assert np.allclose(segments, [[1, 2], [4, 5]], atol=0.05)


def test_voice_detection_rejects_unsupported_audio(tmp_path):
    stereo, short = tmp_path / "s.wav", tmp_path / "t.wav"
    write_wav(stereo, np.zeros(32000), channels=2)
    write_wav(short, np.zeros(100))
    for path in (stereo, short):
        with pytest.raises(SystemExit):
            voz.actividad(str(path))


def lexical_report(tmp_path, capsys, es, he):
    a, b = tmp_path / "es.txt", tmp_path / "he.txt"
    a.write_text(es, encoding="utf-8")
    b.write_text(he, encoding="utf-8")
    revision_lexica.revisar(str(a), str(b),
                            revision_lexica.cargar_reglas(revision_lexica.REGLAS_POR_DEFECTO))
    return capsys.readouterr().out


def test_lexical_review_reports_problems(tmp_path, capsys):
    out = lexical_report(tmp_path, capsys, "Uno.\n\nDos.", "זה עושה שכל!!")
    assert "BLOQUES NO COINCIDEN" in out
    assert "calco de 'hacer sentido'" in out
    assert "(!!, ??, ?!): 1   [!]" in out


def test_lexical_review_accepts_the_sample(capsys):
    revision_lexica.revisar(str(ROOT / "sample/dialogos_es.txt"), str(ROOT / "sample/dialogos_he.txt"),
                            revision_lexica.cargar_reglas(revision_lexica.REGLAS_POR_DEFECTO))
    assert "[!]" not in capsys.readouterr().out


def test_transcription_needs_an_episode_folder():
    result = subprocess.run([sys.executable, str(ROOT / "transcribir_local.py")],
                            capture_output=True, text=True)
    assert result.returncode == 2


def test_sample_srt_matches_the_hebrew_text():
    text = (ROOT / "sample/subtitulos_he.srt").read_text(encoding="utf-8").replace(R, "")
    cues = ["\n".join(b.split("\n")[2:]) for b in text.strip().split("\n\n")]
    assert cues == (ROOT / "sample/dialogos_he.txt").read_text(encoding="utf-8").strip().split("\n\n")
