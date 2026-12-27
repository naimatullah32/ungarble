"""Decides which fonts are broken, and writes a new character map for those only."""

from __future__ import annotations

import os
import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field

import pikepdf
import pypdfium2 as pdfium
from PIL import ImageChops
from pdfminer.psexceptions import PSException

from . import glyphs, ocr
from .learn import Guess, learn

UNKNOWN = "\ufffd"
SEEN_ENOUGH = 5
# These draw arrows, formulas and icons. OCR reads them as letters, so its word means nothing here.
SYMBOL_FONT = re.compile(r"symbol|dingbat|wingding|webding|math|awesome|icon|emoji|(^|\+)(cmsy|cmmi|cmex|msam|msbm|esint|stmary|euex|eufm|rsfs|bbold)|pi-?(one|two|three|four)", re.I)


class UngarbleError(RuntimeError):
    pass


@dataclass
class FontReport:
    name: str
    status: str  # ok, broken, unclear, symbols or unsupported
    letters: int  # how many are drawn in this font
    agreement: float | None  # part of the letters whose stored meaning matches the picture
    problem: str | None = None  # "wrong map" or "no map", for broken fonts
    unknown: list[int] = field(default_factory=list)  # codes that could not be read


@dataclass
class Report:
    pages: int
    pages_read: int
    fonts: list[FontReport]
    output: str | None = None

    @property
    def broken(self) -> bool:
        return any(f.status == "broken" for f in self.fonts)

    @property
    def unclear(self) -> bool:
        return any(f.status == "unclear" for f in self.fonts)

    @property
    def unread_letters(self) -> int:
        return self._unread

    _unread: int = 0

    def as_dict(self) -> dict:
        data = asdict(self)
        data["unread_letters"] = data.pop("_unread")
        return {**data, "broken": self.broken, "unclear": self.unclear}


_SAME = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u00ad": "-", "\u2010": "-", "\u2011": "-", "\u00a0": " ", "\u2217": "*", "\u0131": "i"})


def _same(a: str, b: str) -> bool:
    """Compares loosely, because OCR can't tell a hyphen from a dash."""

    def plain(s: str) -> str:
        return unicodedata.normalize("NFKC", s.translate(_SAME)).strip()

    return plain(a) == plain(b)


def _readable(words: list[ocr.Word], number: int, now: dict[int, str | None]) -> float:
    """Part of the text that already comes out exactly as OCR reads it. Doesn't depend on any guess."""
    right = total = 0
    for word in words:
        if word.glyphs and all(f == number for f, _ in word.glyphs):
            stored = "".join((now.get(c) or UNKNOWN) for _, c in word.glyphs)
            total += len(word.text)
            if _same("".join(stored.split()), word.text):
                right += len(word.text)
    return right / total if total else 0


def _choose_pages(document: glyphs.Document, limit: int | None) -> list[int]:
    """The fewest pages on which every code is seen a few times. Long books need only a part."""
    counts = [Counter(g for g, _ in p.items) for p in document.pages]
    total = sum(counts, Counter())
    need = {g: min(n, SEEN_ENOUGH) for g, n in total.items()}
    left = {i for i, c in enumerate(counts) if c}
    chosen: list[int] = []
    while left and (limit is None or len(chosen) < limit):
        gain, page = max((sum(min(n, need.get(g, 0)) for g, n in counts[i].items()), -i) for i in left)
        if not gain:
            break
        page = -page
        chosen.append(page)
        left.discard(page)
        for g, n in counts[page].items():
            if g in need:
                need[g] -= n
                if need[g] <= 0:
                    del need[g]
    return sorted(chosen)


def _guard(path: str) -> None:
    """Refuses files that must not be changed."""
    try:
        with pikepdf.open(path) as pdf:
            if pdf.is_encrypted:
                raise UngarbleError("This PDF is protected. Save an unprotected copy first, if you are allowed to.")
            form = pdf.Root.get("/AcroForm")
            if form is not None and int(form.get("/SigFlags", 0)) & 1:
                raise UngarbleError("This PDF is digitally signed. Any change would break the signature.")
    except pikepdf.PasswordError:
        raise UngarbleError("This PDF needs a password. Save an unprotected copy first.") from None
    except pikepdf.PdfError as error:
        raise UngarbleError(f"Could not open the PDF: {error}") from None


def _without_map(path: str, numbers) -> set[int]:
    with pikepdf.open(path) as pdf:
        return {n for n in numbers if "/ToUnicode" not in pdf.get_object(n, 0)}


def _analyse(path: str, lang: str, max_pages: int | None, jobs: int | None):
    path = os.fspath(path)
    if not os.path.isfile(path):
        raise UngarbleError(f"File not found: {path}")
    _guard(path)
    try:
        ocr.check_language(lang)
        document = glyphs.read(path)
        chosen = _choose_pages(document, max_pages)
        if not chosen:
            raise UngarbleError("This PDF has no text, only pictures. Use an OCR tool such as OCRmyPDF.")
        words, blank = ocr.read_pages(path, document, chosen, lang, jobs or min(8, os.cpu_count() or 1))
    except ocr.OcrError as error:
        raise UngarbleError(str(error)) from None
    except (PSException, pdfium.PdfiumError, ZeroDivisionError, RecursionError) as error:
        raise UngarbleError(f"This PDF is damaged and could not be read: {error}") from None
    guesses = learn(words, blank)
    trust = sum(w.confidence * len(w.text) for w in words) / max(1, sum(len(w.text) for w in words))

    used = Counter(g for p in document.pages for g, _ in p.items)
    without_map = _without_map(path, document.fonts)
    fonts: list[FontReport] = []
    maps: dict[int, dict[int, str]] = {}
    unread = 0
    for number, font in document.fonts.items():
        codes = {code: n for (f, code), n in used.items() if f == number}
        report = FontReport(str(font.fontname or f"font {number}"), "ok", sum(codes.values()), None)
        fonts.append(report)
        if not glyphs.is_supported(font):
            report.status = "unsupported"
            continue
        if SYMBOL_FONT.search(report.name):
            report.status = "symbols"
            continue
        now = {code: glyphs.current_text(font, code) for code in codes}
        sure: dict[int, Guess] = {c: guesses[number, c] for c in codes if (number, c) in guesses and guesses[number, c].sure}
        visible = {c for c in codes if (number, c) not in blank}
        judged = [c for c in sure if c in visible]
        weight = sum(codes[c] for c in judged)
        if weight < 5:
            # Too little was read to say anything about this font.
            report.status = "unclear" if any(now[c] is None for c in visible) else "ok"
            continue
        agree = sum(codes[c] for c in judged if now[c] and _same(now[c], sure[c].text)) / weight
        # pdfminer can fall back to a table hidden inside the font. Most viewers can't.
        no_map = glyphs.is_wide(font) and number in without_map
        missing = sum(codes[c] for c in visible if now[c] is None) / max(1, sum(codes[c] for c in visible))
        report.agreement = round(agree, 3)
        absent = no_map or missing >= 0.02
        if agree >= 0.8 and not absent:
            continue
        read = sum(codes[c] for c in judged) / max(1, sum(codes[c] for c in visible))
        # A map that is partly right, or a handful of letters, is more likely an OCR mistake
        # than a broken font. So is anything OCR itself struggles with, like the wrong language.
        doubtful = not absent and (agree >= 0.3 or weight < 20 or _readable(words, number, now) >= 0.2)
        if doubtful or trust < 70 or read < 0.6:
            report.status = "unclear"
            continue
        report.status = "broken"
        # When the stored meaning is right wherever it exists, it is better than OCR.
        keep = agree >= 0.8
        report.problem = "no map" if absent else "wrong map"
        new: dict[int, str] = {}
        for code in codes:
            if keep and now[code]:
                new[code] = now[code]
            elif code in sure:
                new[code] = sure[code].text
            else:
                new[code] = UNKNOWN
                report.unknown.append(code)
                unread += codes[code]
        maps[number] = new
    result = Report(len(document.pages), len(chosen), fonts)
    result._unread = unread
    return result, maps, document, chosen


def _cmap(mapping: dict[int, str], wide: bool) -> bytes:
    digits = 4 if wide else 2
    lines = [
        "/CIDInit /ProcSet findresource begin", "12 dict begin", "begincmap",
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
        "/CMapName /Adobe-Identity-UCS def", "/CMapType 2 def",
        "1 begincodespacerange", f"<{'0' * digits}> <{'F' * digits}>", "endcodespacerange",
    ]
    items = sorted(mapping.items())
    for start in range(0, len(items), 100):
        part = items[start : start + 100]
        lines.append(f"{len(part)} beginbfchar")
        lines += [f"<{code:0{digits}X}> <{text.encode('utf-16-be').hex().upper()}>" for code, text in part]
        lines.append("endbfchar")
    lines += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
    return "\n".join(lines).encode("ascii")


def _looks_the_same(a: str, b: str, pages: list[int]) -> bool:
    first, second = pdfium.PdfDocument(a), pdfium.PdfDocument(b)
    try:
        for i in pages:
            one, two = (d[i].render(scale=1.5).to_pil().convert("RGB") for d in (first, second))
            if one.size != two.size or ImageChops.difference(one, two).getbbox():
                return False
        return True
    finally:
        first.close()
        second.close()


def check(path, lang: str = "eng", *, max_pages: int | None = None, jobs: int | None = None) -> Report:
    """Says which fonts have a wrong or missing character map. Writes nothing."""
    return _analyse(path, lang, max_pages, jobs)[0]


def fix(path, output, lang: str = "eng", *, max_pages: int | None = None, jobs: int | None = None) -> Report:
    """Repairs the broken fonts and saves the result as ``output``. Writes nothing when no font is broken."""
    path, output = os.fspath(path), os.fspath(output)
    if os.path.exists(output) and os.path.samefile(path, output):
        raise UngarbleError("The output must be another file, so that your original stays safe.")
    report, maps, document, chosen = _analyse(path, lang, max_pages, jobs)
    if not maps:
        return report
    part = output + ".part"
    try:
        with pikepdf.open(path) as pdf:
            for number, mapping in maps.items():
                font = pdf.get_object(number, 0)
                font.ToUnicode = pdf.make_stream(_cmap(mapping, glyphs.is_wide(document.fonts[number])))
            pdf.save(part)
        if not _looks_the_same(path, part, chosen):
            raise UngarbleError("The repaired PDF would look different, so it was not saved. Please report this file.")
        os.replace(part, output)
    finally:
        if os.path.exists(part):
            os.remove(part)
    report.output = output
    return report
