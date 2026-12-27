import random
import unicodedata

import pikepdf

from ungarble import glyphs
from ungarble.repair import _cmap


def used_codes(document):
    used = {}
    for page in document.pages:
        for (font, code), _ in page.items:
            used.setdefault(font, set()).add(code)
    return used


def garble(source, target, how="shuffle"):
    """Breaks a healthy PDF the way bad exporters do: a wrong character map, or none at all."""
    document = glyphs.read(str(source))
    dice = random.Random(4)
    with pikepdf.open(source) as pdf:
        for number, codes in used_codes(document).items():
            font, stored = document.fonts[number], pdf.get_object(number, 0)
            if how == "remove":
                del stored["/ToUnicode"]
                continue
            codes = sorted(codes)
            letters = [glyphs.current_text(font, c) or "?" for c in codes]
            dice.shuffle(letters)
            stored.ToUnicode = pdf.make_stream(_cmap(dict(zip(codes, letters)), glyphs.is_wide(font)))
        pdf.save(target)
    return target


def accuracy(original, repaired):
    """Compares every drawn letter with the healthy original."""
    a, b = glyphs.read(str(original)), glyphs.read(str(repaired))

    def text(document, glyph):
        return unicodedata.normalize("NFKC", glyphs.current_text(document.fonts[glyph[0]], glyph[1]) or "")

    right = total = 0
    for p, q in zip(a.pages, b.pages, strict=True):
        for (g, _), (h, _) in zip(p.items, q.items, strict=True):
            if text(a, g).strip():
                total += 1
                right += text(a, g) == text(b, h)
    return right / total
