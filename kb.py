"""Knowledge base: loads Markdown docs, splits them into chunks, retrieves the most relevant ones.

Uses TF-IDF so it runs locally with no embedding API costs. Swap `KnowledgeBase.search`
for a vector DB (pgvector, Qdrant) when a client has thousands of documents.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass
class Chunk:
    source: str
    title: str
    text: str


def split_markdown(source: str, content: str) -> list[Chunk]:
    """One chunk per '## ' section; the file's '# ' heading is kept as context."""
    doc_title = ""
    m = re.search(r"^# (.+)$", content, re.MULTILINE)
    if m:
        doc_title = m.group(1).strip()
    chunks: list[Chunk] = []
    for section in re.split(r"^## ", content, flags=re.MULTILINE)[1:]:
        heading, _, body = section.partition("\n")
        body = body.strip()
        if body:
            title = f"{doc_title} — {heading.strip()}" if doc_title else heading.strip()
            chunks.append(Chunk(source=source, title=title, text=body))
    if not chunks and content.strip():
        chunks.append(Chunk(source=source, title=doc_title or source, text=content.strip()))
    return chunks


# Common ways customers phrase things that don't share words with the docs.
SYNONYMS = {
    r"\b(cost|costs|how much|price|pricing|expensive|cheap)\b": "prices",
    r"\b(open|close|closed|hours|when)\b": "opening hours",
    r"\b(park|parking|car|address|where)\b": "location parking",
    r"\b(cancel|cancelling|canceling|reschedule)\b": "cancellation policy",
    r"\b(book|booking|appointment|schedule)\b": "booking appointment",
}


def expand_query(query: str) -> str:
    extra = [term for pattern, term in SYNONYMS.items() if re.search(pattern, query, re.IGNORECASE)]
    return " ".join([query, *extra])


class KnowledgeBase:
    def __init__(self, chunks: list[Chunk]):
        if not chunks:
            raise ValueError("Knowledge base is empty")
        self.chunks = chunks
        self._vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
        # Headings are repeated so a section titled "Prices" wins for price questions.
        self._matrix = self._vectorizer.fit_transform(f"{c.title}\n{c.title}\n{c.text}" for c in chunks)

    @classmethod
    def from_folder(cls, folder: str | Path) -> "KnowledgeBase":
        chunks: list[Chunk] = []
        for path in sorted(Path(folder).glob("*.md")):
            chunks.extend(split_markdown(path.name, path.read_text(encoding="utf-8")))
        return cls(chunks)

    def is_small(self, max_chars: int = 8000) -> bool:
        return sum(len(c.text) for c in self.chunks) <= max_chars

    def search(self, query: str, k: int = 3, min_score: float = 0.05) -> list[tuple[Chunk, float]]:
        scores = cosine_similarity(self._vectorizer.transform([expand_query(query)]), self._matrix)[0]
        ranked = sorted(zip(self.chunks, scores), key=lambda x: x[1], reverse=True)
        return [(c, float(s)) for c, s in ranked[:k] if s >= min_score]
