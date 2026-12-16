"""Okapi BM25 retrieval, written from scratch (same implementation as the CiteRAG project).

BM25 is a strong, cheap baseline for small corpora and needs no GPU or API key.
The class also exposes IDF weights, which the evidence gate reuses.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from .ingest import Chunk

STOPWORDS = frozenset(
    """a an and are as at be by can could do does did for from has have how i if in into is it
    its me my of on or our so that the their them then there these this to was we what when where
    which who why will with you your yours am any about after before up out not no yes than too
    very just also should would may might must many much happen happens use used get way""".split()
)

SUFFIXES = ("ing", "ed", "es", "s")


def stem(token: str) -> str:
    """Tiny suffix stripper so "includes", "included" and "include" all match.

    It is deliberately crude (not Porter): it only has to map both the question and
    the documents to the same form, and it is applied the same way on both sides.
    """
    for suffix in SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 4 and not token.endswith("ss"):
            token = token[: -len(suffix)]
            break
    if len(token) > 4 and token.endswith("e"):
        token = token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens, stopwords removed, light stemming."""
    return [stem(tok) for tok in re.findall(r"[a-z0-9]+", text.lower()) if tok not in STOPWORDS]


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float
    rank: int


class BM25Retriever:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        if not chunks:
            raise ValueError("BM25Retriever needs at least one chunk")
        self.chunks = chunks
        self.k1, self.b = k1, b
        # Title and section are indexed with the text so "refund" finds the "Refunds" section.
        self._docs = [tokenize(f"{c.title} {c.section} {c.text}") for c in chunks]
        self._tf = [Counter(d) for d in self._docs]
        self._len = [len(d) for d in self._docs]
        self._avg = sum(self._len) / len(self._len)
        df: Counter[str] = Counter()
        for doc in self._docs:
            df.update(set(doc))
        n = len(self._docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        # A term the corpus never mentions is the strongest sign of missing evidence.
        self.unseen_idf = math.log(1 + (n + 0.5) / 0.5)

    def term_idf(self, term: str) -> float:
        return self.idf.get(term, self.unseen_idf)

    def score(self, query_terms: list[str], i: int) -> float:
        tf, length = self._tf[i], self._len[i]
        total = 0.0
        for term in query_terms:
            f = tf.get(term, 0)
            if not f:
                continue
            norm = f + self.k1 * (1 - self.b + self.b * length / self._avg)
            total += self.idf[term] * f * (self.k1 + 1) / norm
        return total

    def search(self, query: str, k: int = 4) -> list[Hit]:
        terms = tokenize(query)
        if not terms:
            return []
        scored = [(self.score(terms, i), i) for i in range(len(self.chunks))]
        scored = [s for s in scored if s[0] > 0]
        scored.sort(key=lambda s: (-s[0], s[1]))
        return [Hit(self.chunks[i], round(s, 4), r + 1) for r, (s, i) in enumerate(scored[:k])]
