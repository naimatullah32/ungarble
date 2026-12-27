"""Works out what each character code means, by letting every word vote.

OCR misreads single letters, but a code draws the same shape every time. The right letter
therefore wins the vote, even when OCR is wrong in some places.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass

from .glyphs import Glyph
from .ocr import Word

ROUNDS = 4


@dataclass
class Guess:
    text: str
    share: float  # part of the votes that agree
    weight: float  # number of votes, each worth up to 1

    @property
    def sure(self) -> bool:
        return self.weight >= 0.5 and self.share >= 0.6


def _align(glyphs: list[Glyph], text: str, cost) -> list[tuple[Glyph, str]] | None:
    """Cheapest way to spread the text over the glyphs. One glyph may stand for up to 3 letters (ffi)."""
    n, m = len(glyphs), len(text)
    best = [[math.inf] * (m + 1) for _ in range(n + 1)]
    back: dict[tuple[int, int], tuple[int, int]] = {}
    best[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            here = best[i][j]
            if here == math.inf:
                continue
            if j < m and here + 4 < best[i][j + 1]:
                best[i][j + 1], back[i, j + 1] = here + 4, (i, j)
            if i < n:
                for size in range(min(3, m - j) + 1):
                    total = here + (5 if size == 0 else cost(glyphs[i], text[j : j + size]))
                    if total < best[i + 1][j + size]:
                        best[i + 1][j + size], back[i + 1, j + size] = total, (i, j)
    if best[n][m] / n > 3.2:
        return None
    pairs = []
    i, j = n, m
    while (i, j) != (0, 0):
        a, b = back[i, j]
        if a < i and b < j:
            pairs.append((glyphs[a], text[b:j]))
        i, j = a, b
    return pairs


def learn(words: list[Word], blank: set[Glyph]) -> dict[Glyph, Guess]:
    votes: dict[Glyph, Counter] = defaultdict(Counter)
    words = [Word(w.text, w.confidence, [g for g in w.glyphs if g not in blank]) for w in words]
    for word in words:
        if len(word.glyphs) == len(word.text) and word.confidence > 30:
            for glyph, letter in zip(word.glyphs, word.text):
                votes[glyph][letter] += word.confidence / 100

    for _ in range(ROUNDS):
        totals = {glyph: sum(v.values()) for glyph, v in votes.items()}

        def cost(glyph: Glyph, text: str) -> float:
            known = votes.get(glyph)
            extra = len(text) - 1
            if not known:
                return 2.5 + 1.5 * extra
            seen = known.get(text, 0)
            return min(6, -math.log((seen + 0.02) / (totals[glyph] + 0.5))) + (0 if seen else 1.2 * extra)

        better: dict[Glyph, Counter] = defaultdict(Counter)
        for word in words:
            n, m = len(word.glyphs), len(word.text)
            if not n or abs(n - m) > max(3, n / 2) or word.confidence < 20:
                continue
            for glyph, text in _align(word.glyphs, word.text, cost) or ():
                better[glyph][text] += word.confidence / 100
        votes = better

    guesses = {glyph: Guess(" ", 1, 1) for glyph in blank}
    for glyph, v in votes.items():
        text, weight = v.most_common(1)[0]
        total = sum(v.values())
        guesses[glyph] = Guess(text, weight / total, total)
    return guesses
