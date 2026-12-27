"""Breaks healthy PDFs, repairs them with ungarble and with OCRmyPDF, and compares the words.

    git clone --depth 1 https://github.com/mozilla/pdf.js
    pip install ocrmypdf
    python benchmarks/compare.py pdf.js/test/pdfs/issue1350.pdf ...

Needs pdftotext. Use PDFs whose text copies correctly: their own words are the right answer.
"""

import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "tests"))
from helpers import garble

import ungarble


def words(path):
    text = subprocess.run(["pdftotext", str(path), "-"], capture_output=True, encoding="utf-8", errors="replace").stdout
    return Counter(re.findall(r"\w{2,}", unicodedata.normalize("NFKC", text)))


def found(right, path):
    return sum((right & words(path)).values()) / max(1, sum(right.values()))


print("| File | Pages | Broken | ungarble | OCRmyPDF | Size | ungarble | OCRmyPDF |\n| --- | --- | --- | --- | --- | --- | --- | --- |")
for source in map(Path, sys.argv[1:]):
    with tempfile.TemporaryDirectory() as folder:
        broken, a, b = (Path(folder) / n for n in ("broken.pdf", "a.pdf", "b.pdf"))
        garble(source, broken)
        right, start = words(source), time.time()
        report = ungarble.fix(broken, a)
        middle = time.time()
        subprocess.run(["ocrmypdf", "-q", "--force-ocr", "--output-type", "pdf", str(broken), str(b)], check=True)
        end = time.time()
        if not report.output:
            print(f"| {source.name} | {report.pages} | not repaired |")
            continue
        kb = [round(p.stat().st_size / 1024) for p in (source, a, b)]
        print(f"| {source.name} | {report.pages} | {found(right, broken):.1%} | {found(right, a):.1%} | {found(right, b):.1%} | {kb[0]} KB | {kb[1]} KB, {middle - start:.0f} s | {kb[2]} KB, {end - middle:.0f} s |")
