"""Runs Tesseract on page pictures and says which glyphs lie inside each word it read."""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from statistics import median

import pypdfium2 as pdfium

from .glyphs import Document, Glyph

DPI = 300
_WORD = re.compile(r"class='ocrx_word'[^>]*title='bbox (\d+) (\d+) (\d+) (\d+); x_wconf (\d+)'[^>]*>(.*?)</span>", re.S)


class OcrError(RuntimeError):
    pass


@dataclass
class Word:
    text: str
    confidence: int
    glyphs: list[Glyph]


def tesseract() -> str:
    path = os.environ.get("TESSERACT") or shutil.which("tesseract")
    if not path and os.name == "nt":
        path = next((p for p in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",) if os.path.exists(p)), None)
    if path and not shutil.which(path):
        raise OcrError(f"TESSERACT points to a program that doesn't exist: {path}")
    if not path:
        raise OcrError("Tesseract is not installed. See https://tesseract-ocr.github.io/tessdoc/Installation.html")
    return path


def check_language(lang: str) -> None:
    done = subprocess.run([tesseract(), "--list-langs"], capture_output=True, text=True, encoding="utf-8")
    installed = set((done.stdout + done.stderr).split())
    missing = [part for part in lang.split("+") if part not in installed]
    if missing:
        raise OcrError(f"Tesseract has no language data for: {', '.join(missing)}. Install it, or choose another with --lang.")


def _read(image, lang: str) -> list[tuple[tuple[int, ...], int, str]]:
    with tempfile.TemporaryDirectory() as folder:
        picture = os.path.join(folder, "page.png")
        image.save(picture)
        done = subprocess.run(
            [tesseract(), picture, "stdout", "-l", lang, "--dpi", str(DPI), "--psm", "3", "hocr"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        )
    if done.returncode:
        raise OcrError(f"Tesseract failed: {done.stderr.strip()[-300:]}")
    words = []
    for match in _WORD.finditer(done.stdout):
        text = html.unescape(re.sub(r"<[^>]+>", "", match[6])).strip()
        if text:
            words.append((tuple(int(match[i]) for i in range(1, 5)), int(match[5]), text))
    return words


def is_rtl(text: str) -> bool:
    kinds = [unicodedata.bidirectional(c) for c in text]
    return sum(k in ("R", "AL") for k in kinds) > sum(k == "L" for k in kinds)


def render(pdf: pdfium.PdfDocument, index: int):
    page = pdf[index]
    # pdfminer measures from the media box, so the picture must show all of it.
    page.set_cropbox(*page.get_mediabox())
    # Very large pages would need gigabytes, so they get a lower resolution.
    scale = min(DPI / 72, 10000 / max(page.get_size()))
    return page.render(scale=scale).to_pil().convert("L")


def _match(document: Document, index: int, image, words) -> tuple[list[Word], dict[Glyph, list[int]]]:
    page = document.pages[index]
    width, height = image.size
    sx, sy = width / page.width, height / page.height
    grid = defaultdict(list)
    for number, (box, _, _) in enumerate(words):
        for x in range(box[0] // 100, box[2] // 100 + 1):
            for y in range(box[1] // 50, box[3] // 50 + 1):
                grid[x, y].append(number)
    inside = defaultdict(list)
    ink: dict[Glyph, list[int]] = defaultdict(list)
    for glyph, (x0, y0, x1, y1) in page.items:
        left, right, top, bottom = x0 * sx, x1 * sx, height - y1 * sy, height - y0 * sy
        cx, cy = (left + right) / 2, (top + bottom) / 2
        for number in grid[int(cx) // 100, int(cy) // 50]:
            box = words[number][0]
            if box[0] - 2 <= cx <= box[2] + 2 and box[1] - 6 <= cy <= box[3] + 6:
                inside[number].append((cx, glyph))
                break
        # Measure the contrast in the middle of the glyph, to recognise spaces. Neighbours may stick
        # into the edges. Marks have no width of their own, so they can't be judged this way.
        if len(ink[glyph]) < 5 and right - left > 3:
            edge = (right - left) * 0.2
            area = (max(0, int(left + edge)), max(0, int(top)), min(width, int(right - edge) + 1), min(height, int(bottom) + 1))
            if area[0] < area[2] and area[1] < area[3]:
                low, high = image.crop(area).getextrema()
                ink[glyph].append(high - low)
    found = []
    for number, glyphs in inside.items():
        _, confidence, text = words[number]
        glyphs.sort(key=lambda g: g[0], reverse=is_rtl(text))
        found.append(Word(text, confidence, [g for _, g in glyphs]))
    return found, ink


def read_pages(path: str, document: Document, indexes: list[int], lang: str, jobs: int) -> tuple[list[Word], set[Glyph]]:
    """Returns the words with their glyphs, and the glyphs that draw nothing."""
    words: list[Word] = []
    ink: dict[Glyph, list[int]] = defaultdict(list)
    pdf = pdfium.PdfDocument(path)
    try:
        with ThreadPoolExecutor(jobs) as pool:
            for start in range(0, len(indexes), jobs):
                part = indexes[start : start + jobs]
                images = [render(pdf, i) for i in part]
                for index, image, read in zip(part, images, pool.map(lambda im: _read(im, lang), images)):
                    found, contrast = _match(document, index, image, read)
                    words += found
                    for glyph, values in contrast.items():
                        ink[glyph] += values
    finally:
        pdf.close()
    return words, {glyph for glyph, values in ink.items() if values and median(values) < 25}
