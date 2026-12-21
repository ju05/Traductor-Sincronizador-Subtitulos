import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import check_srt  # noqa: E402

RULES = json.loads((ROOT / "config" / "rules.example.json").read_text(encoding="utf-8"))["srt"]
R = "\u200f"
GOOD = (f"1\n00:00:01,000 --> 00:00:03,000\n{R}שלום.{R}\n\n"
        f"2\n00:00:03,100 --> 00:00:05,000\n{R}מה שלומך?{R}\n")


def messages(text, **changes):
    return " | ".join(m for _, m in check_srt.check(text, {**RULES, **changes}))


def test_valid_text_has_no_problems():
    assert messages(GOOD) == ""


@pytest.mark.parametrize("old, new, expected", [
    ("00:00:03,100 -->", "00:00:02,900 -->", "overlaps"),
    ("00:00:03,100 -->", "00:00:03,010 -->", "gap too small"),
    ("--> 00:00:05,000", "--> 00:00:03,500", "too short"),
    ("--> 00:00:05,000", "--> 00:00:15,000", "too long"),
    ("--> 00:00:05,000", "--> 00:00:03,000", "end time is not after"),
    ("00:00:03,100", "00:00:03.100", "invalid timecode"),
    ("00:00:03,100", "00:61:03,100", "invalid timecode"),
    ("\n2\n", "\n3\n", "expected number 2"),
    ("מה שלומך?", "א" * 43, "43 characters"),
    ("מה שלומך?", "א" * 40, "reading speed too high"),
    (f"שלום.{R}", "שלום.", "not wrapped in RLM"),
    (f"{R}שלום.{R}", f"{R}א{R}\n{R}ב{R}\n{R}ג{R}", "has 3 lines"),
    (f"{R}שלום.{R}\n", "", "has no text"),
    (f"{R}מה שלומך?{R}", f"{R}א{R}\n\n{R}ב{R}", "invalid timecode"),
])
def test_each_problem_is_reported(old, new, expected):
    assert old in GOOD
    assert expected in messages(GOOD.replace(old, new, 1))


def test_overlap_with_a_subtitle_that_is_not_adjacent():
    text = ("1\n00:00:01,000 --> 00:00:07,000\na\n\n2\n00:00:02,000 --> 00:00:03,000\nb\n\n"
            "3\n00:00:04,000 --> 00:00:05,000\nc\n")
    assert messages(text, direction_marks="ignore").count("overlaps") == 2


def test_direction_marks_can_be_forbidden():
    assert "invisible" in messages(GOOD, direction_marks="forbid")


def test_empty_file_is_a_problem():
    assert "no subtitles" in messages("")


def test_exit_codes(tmp_path):
    good, bad, latin = tmp_path / "a.srt", tmp_path / "b.srt", tmp_path / "c.srt"
    good.write_text(GOOD, encoding="utf-8")
    bad.write_text(GOOD.replace("00:00:03,100", "00:00:02,000"), encoding="utf-8")
    latin.write_bytes(b"\xff\xfe\xe9")
    assert check_srt.main([str(good)]) == 0
    assert check_srt.main([str(bad)]) == 1
    assert check_srt.main([str(latin)]) == 2


def test_published_sample_passes():
    assert check_srt.main([str(ROOT / "sample" / "subtitulos_he.srt")]) == 0
