"""Reads which character code is drawn where, without trusting what the PDF says it means."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from pdfminer.cmapdb import IdentityCMap, IdentityCMapByte
from pdfminer.converter import PDFLayoutAnalyzer
from pdfminer.layout import LTChar
from pdfminer.pdffont import PDFCIDFont, PDFFont
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage

logging.getLogger("pdfminer").setLevel(logging.ERROR)

Glyph = tuple[int, int]  # (object number of the font, character code)


@dataclass
class Page:
    width: float
    height: float
    items: list[tuple[Glyph, tuple[float, float, float, float]]] = field(default_factory=list)


class _Resources(PDFResourceManager):
    def get_font(self, objid, spec):
        font = super().get_font(objid, spec)
        if objid:
            font.object_number = objid
        return font


class _Recorder(PDFLayoutAnalyzer):
    def __init__(self, resources):
        super().__init__(resources, laparams=None)
        self.pages: list[Page] = []
        self.fonts: dict[int, PDFFont] = {}

    def begin_page(self, page, ctm):
        super().begin_page(page, ctm)
        self.items = []

    def render_char(self, matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate):
        advance = super().render_char(matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate)
        number = getattr(font, "object_number", None)
        char = self.cur_item._objs[-1] if self.cur_item._objs else None
        if number and isinstance(char, LTChar):
            self.fonts[number] = font
            self.items.append(((number, cid), char.bbox))
        return advance

    def receive_layout(self, page):
        self.pages.append(Page(page.width, page.height, self.items))


@dataclass
class Document:
    pages: list[Page]
    fonts: dict[int, PDFFont]


def read(path: str) -> Document:
    resources = _Resources()
    recorder = _Recorder(resources)
    interpreter = PDFPageInterpreter(resources, recorder)
    with open(path, "rb") as file:
        for page in PDFPage.get_pages(file, check_extractable=False):
            interpreter.process_page(page)
    return Document(recorder.pages, recorder.fonts)


def is_wide(font: PDFFont) -> bool:
    """True when every character code is two bytes long."""
    return isinstance(font, PDFCIDFont)


def is_embedded(font: PDFFont) -> bool:
    return any(key in font.descriptor for key in ("FontFile", "FontFile2", "FontFile3"))


def is_supported(font: PDFFont) -> bool:
    if isinstance(font, PDFCIDFont) and not is_embedded(font):
        return False  # viewers choose their own font and meaning here
    # With other CMaps, pdfminer returns glyph numbers that can't be turned back into codes.
    if not isinstance(font, PDFCIDFont):
        return True
    return isinstance(font.cmap, IdentityCMap) and not isinstance(font.cmap, IdentityCMapByte)


def current_text(font: PDFFont, code: int) -> str | None:
    """What a good text extractor gets for this code today."""
    try:
        text = font.to_unichr(code)
    except Exception:
        return None
    if not text or text == "\x00" or text.startswith("(cid:"):
        return None
    return text
