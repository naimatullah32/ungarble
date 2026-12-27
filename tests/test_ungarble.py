import json
import shutil
import subprocess
from pathlib import Path

import pikepdf
import pypdfium2 as pdfium
import pytest
from helpers import accuracy, garble

import ungarble
from ungarble import cli, ocr
from ungarble.learn import learn
from ungarble.ocr import Word

DATA = Path(__file__).parent / "data"
LANGS = subprocess.run([ocr.tesseract(), "--list-langs"], capture_output=True, text=True).stdout.split()


@pytest.mark.parametrize("lang,file", [("eng", "en.pdf"), ("deu", "de.pdf"), ("rus", "ru.pdf")])
@pytest.mark.parametrize("how", ["shuffle", "remove"])
def test_repairs_every_letter(tmp_path, lang, file, how):
    if lang not in LANGS:
        pytest.skip(f"no Tesseract data for {lang}")
    broken = garble(DATA / file, tmp_path / "broken.pdf", how)
    report = ungarble.fix(broken, tmp_path / "out.pdf", lang)
    assert report.broken and report.output
    assert accuracy(DATA / file, tmp_path / "out.pdf") > 0.99


def test_healthy_pdf_is_left_alone(tmp_path):
    report = ungarble.fix(DATA / "en.pdf", tmp_path / "out.pdf")
    assert not report.broken and report.output is None
    assert not (tmp_path / "out.pdf").exists()


def test_page_looks_identical_and_original_is_untouched(tmp_path):
    broken = garble(DATA / "en.pdf", tmp_path / "broken.pdf")
    before = broken.read_bytes()
    ungarble.fix(broken, tmp_path / "out.pdf")
    assert broken.read_bytes() == before
    pictures = []
    for path in (broken, tmp_path / "out.pdf"):
        pdf = pdfium.PdfDocument(path)
        pictures.append([page.render(scale=2).to_pil().tobytes() for page in pdf])
        pdf.close()
    assert pictures[0] == pictures[1]


def test_wrong_language_is_refused_not_guessed(tmp_path):
    broken = garble(DATA / "ru.pdf", tmp_path / "broken.pdf")
    report = ungarble.fix(broken, tmp_path / "out.pdf", "eng")
    assert report.unclear and report.output is None


def test_refuses_to_overwrite_the_original(tmp_path):
    copy = shutil.copy(DATA / "en.pdf", tmp_path / "a.pdf")
    with pytest.raises(ungarble.UngarbleError, match="another file"):
        ungarble.fix(copy, copy)


def test_refuses_protected_signed_empty_and_damaged_files(tmp_path):
    with pikepdf.open(DATA / "en.pdf") as pdf:
        pdf.save(tmp_path / "locked.pdf", encryption=pikepdf.Encryption(owner="o", user="u"))
        pdf.Root.AcroForm = pikepdf.Dictionary(SigFlags=3, Fields=[])
        pdf.save(tmp_path / "signed.pdf")
    with pikepdf.new() as pdf:
        pdf.add_blank_page()
        pdf.save(tmp_path / "blank.pdf")
    (tmp_path / "damaged.pdf").write_bytes(b"not a pdf")
    for name, message in {"locked": "password", "signed": "signature", "blank": "no text", "damaged": "Could not open", "missing": "not found"}.items():
        with pytest.raises(ungarble.UngarbleError, match=message):
            ungarble.check(tmp_path / f"{name}.pdf")


def test_unknown_language_is_explained():
    with pytest.raises(ungarble.UngarbleError, match="no language data for: xxx"):
        ungarble.check(DATA / "en.pdf", "xxx")


def test_votes_beat_ocr_mistakes_and_find_ligatures():
    codes = {c: (1, ord(c)) for c in "ofice"}
    ligature = (1, 999)
    clean = [Word("office", 90, [codes["o"], ligature, codes["c"], codes["e"]])] * 6
    singles = [Word("foe", 90, [codes["f"], codes["o"], codes["e"]])] * 3 + [Word("ice", 90, [codes["i"], codes["c"], codes["e"]])] * 3
    mistakes = [Word("0ffice", 60, [codes["o"], ligature, codes["c"], codes["e"]])] * 2
    guesses = learn(clean + singles + mistakes, set())
    assert guesses[ligature].text == "ffi"
    assert guesses[codes["o"]].text == "o"


def test_command_line(tmp_path, capsys):
    broken = garble(DATA / "en.pdf", tmp_path / "broken.pdf")
    assert cli.main([str(broken), "--check"]) == 1
    assert cli.main([str(broken)]) == 0
    assert (tmp_path / "broken.fixed.pdf").exists()
    capsys.readouterr()
    assert cli.main([str(tmp_path / "broken.fixed.pdf"), "--check", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["broken"] is False
    assert cli.main([str(tmp_path / "nothing.pdf")]) == 2


def test_wrong_tesseract_path_is_explained(monkeypatch):
    monkeypatch.setenv("TESSERACT", "/nope/tesseract")
    with pytest.raises(ungarble.UngarbleError, match="doesn't exist"):
        ungarble.check(DATA / "en.pdf")
