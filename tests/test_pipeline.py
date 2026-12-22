import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import align_words  # noqa: E402
import build_srt  # noqa: E402
import check_srt  # noqa: E402
import fix_rtl  # noqa: E402
import translate  # noqa: E402

RULES = json.loads((ROOT / "config" / "rules.example.json").read_text(encoding="utf-8"))["srt"]


def heard(*items):
    return [{"word": w, "start": s, "end": e} for w, s, e in items]


# ---------------------------------------------------------------- timing
def test_words_of_drops_punctuation_and_keeps_accents():
    assert align_words.words_of("¿Por qué está\noscureciendo? 15") == [
        "por", "qué", "está", "oscureciendo"]


def test_a_model_without_word_list_support_is_rejected(tmp_path):
    with pytest.raises(SystemExit, match="does not accept a word list"):
        align_words.main(["a.wav", "es.txt", "out.json", "--model", str(tmp_path)])


def test_blocks_get_the_times_of_their_first_and_last_word():
    words = heard(("hola", 1, 1.4), ("juan", 1.5, 2), ("adiós", 5, 5.6))
    assert build_srt.time_blocks(["Hola, Juan.", "¡Adiós!"], words) == [
        (1, 2, True), (5, 5.6, True)]


def test_a_missed_block_is_kept_and_marked_as_estimated():
    words = heard(("uno", 1, 2), ("tres", 5, 6))
    assert build_srt.time_blocks(["Uno.", "Dos.", "Tres."], words)[1] == (3, 4, False)


def test_no_match_is_an_error():
    with pytest.raises(ValueError, match="no word"):
        build_srt.time_blocks(["Hola."], heard(("adiós", 1, 2)))


def test_a_short_word_stays_long_enough_to_read():
    assert build_srt.fit_times([(1, 1.2, True)], ["כן"], RULES) == [(1, 2)]


def test_a_subtitle_never_covers_the_next_one():
    (_, end), (start, _) = build_srt.fit_times([(1, 3, True), (3.1, 5, True)], ["א", "ב"], RULES)
    assert start == 3.1
    assert end == pytest.approx(3.1 - RULES["min_gap_s"])


def test_blocks_with_the_same_time_still_give_a_valid_order():
    times = build_srt.fit_times([(1, 2, False)] * 3, ["א"] * 3, RULES)
    assert all(start < end for start, end in times)
    assert all(a[1] < b[0] for a, b in zip(times, times[1:]))


def test_timecode():
    assert build_srt.timecode(3723.0456) == "01:02:03,046"


def test_built_file_passes_the_existing_checks(tmp_path):
    words, es, he, srt = (tmp_path / n for n in ("w.json", "es.txt", "he.txt", "out.srt"))
    words.write_text(json.dumps({"words": heard(("hola", 1, 2), ("adiós", 5, 6))}), encoding="utf-8")
    es.write_text("Hola.\n\nAdiós.", encoding="utf-8")
    he.write_text("שלום.\n\nלהתראות.", encoding="utf-8")
    build_srt.main([str(words), str(es), str(he), str(srt)])
    fix_rtl.procesar(str(srt))
    assert check_srt.main([str(srt)]) == 0


def test_different_block_counts_stop_the_build(tmp_path):
    words, es, he = (tmp_path / n for n in ("w.json", "es.txt", "he.txt"))
    words.write_text('{"words": []}', encoding="utf-8")
    es.write_text("Uno.\n\nDos.", encoding="utf-8")
    he.write_text("אחת.", encoding="utf-8")
    with pytest.raises(SystemExit, match="2 Spanish blocks but 1 Hebrew"):
        build_srt.main([str(words), str(es), str(he), str(tmp_path / "out.srt")])


# ----------------------------------------------- translation (no real API calls)
class FakeClient:
    """Stands in for the Anthropic client and answers with the given function."""

    def __init__(self, answer):
        self.answer = answer
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self.parse))

    def parse(self, **request):
        self.requests.append(request)
        text = request["messages"][0]["content"].split("Translate these blocks:\n")[1]
        subtitles = [translate.Subtitle(number=b["number"], hebrew=self.answer(b["number"]))
                     for b in json.loads(text)]
        return SimpleNamespace(stop_reason="end_turn",
                               parsed_output=translate.Translation(subtitles=subtitles))


def run_translation(monkeypatch, tmp_path, answer, blocks=3):
    es, he = tmp_path / "es.txt", tmp_path / "he.txt"
    es.write_text("\n\n".join("Bloque %d." % n for n in range(1, blocks + 1)), encoding="utf-8")
    client = FakeClient(answer)
    monkeypatch.setattr(translate.anthropic, "Anthropic", lambda: client)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    translate.main([str(es), str(he)])
    return client, he


def test_translation_keeps_one_block_per_block_across_batches(monkeypatch, tmp_path):
    monkeypatch.setattr(translate, "BATCH", 2)
    client, he = run_translation(monkeypatch, tmp_path, lambda n: "שורה %d\n\nשנייה" % n)
    assert translate.leer_bloques(he) == ["שורה %d\nשנייה" % n for n in (1, 2, 3)]
    assert len(client.requests) == 2
    assert "שורה 2" in client.requests[1]["messages"][0]["content"]


def test_translation_continues_after_the_saved_blocks(monkeypatch, tmp_path):
    (tmp_path / "he.txt").write_text("נבדק.\n", encoding="utf-8")
    client, he = run_translation(monkeypatch, tmp_path, lambda n: "חדש %d" % n)
    assert translate.leer_bloques(he) == ["נבדק.", "חדש 2", "חדש 3"]
    assert len(client.requests) == 1


def test_an_empty_translation_stops_and_saves_nothing(monkeypatch, tmp_path):
    with pytest.raises(SystemExit, match="block 2 came back empty"):
        run_translation(monkeypatch, tmp_path, lambda n: "" if n == 2 else "א")
    assert not (tmp_path / "he.txt").exists()


def test_missing_or_reordered_blocks_are_rejected():
    subtitles = [translate.Subtitle(number=n, hebrew="א") for n in (1, 3)]
    with pytest.raises(ValueError, match="asked for blocks 1-3"):
        translate.check_batch(subtitles, 0, 3)


def test_translation_needs_a_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY"):
        translate.main(["es.txt", "he.txt"])
