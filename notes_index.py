"""
notes_index.py - Loads course notes, splits them into chunks and finds the
chunks that best match a question (the "retrieval" half of RAG).

Retrieval uses BM25 keyword ranking written in plain Python, so the app needs
no vector database, no embedding model download and no GPU. Every chunk keeps
the file name and page number it came from, so answers can cite their source.
"""

import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field

from pypdf import PdfReader
from pypdf.errors import PdfReadError

# ── Settings ───────────────────────────────────────────────────────────────────
CHUNK_SIZE_WORDS = 180      # roughly 1 short paragraph-group per chunk
CHUNK_OVERLAP_WORDS = 40    # overlap so an idea split across chunks is not lost
SUPPORTED_EXTENSIONS = (".pdf", ".txt", ".md")
BM25_K1 = 1.5               # standard BM25 term-frequency saturation
BM25_B = 0.75               # standard BM25 length normalisation

# Very common words that carry no meaning for search.
STOP_WORDS = set("""
a an and are as at be been but by can could did do does for from had has have how
i if in into is it its me my of on or our so than that the their them then there
these they this to was we were what when where which who why will with would you
your about also any just more most not only other such some
""".split())


@dataclass
class Chunk:
    """One searchable piece of a document, remembering where it came from."""
    text: str
    source: str          # file name, e.g. "week3_lecture.pdf"
    page: int            # 1-based page number (text/markdown files count as page 1)
    tokens: list = field(default_factory=list, repr=False)

    def citation(self) -> str:
        """Return a short human-readable label such as 'week3.pdf p.4'."""
        return f"{self.source} p.{self.page}"


class NotesIndexError(Exception):
    """Raised when a file cannot be read or contains no usable text."""


def tokenize(text: str) -> list:
    """Lower-case the text, split it into words and drop stop words."""
    words = re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.lower())
    return [w for w in words if w not in STOP_WORDS and len(w) > 1]


def read_pages(path: str) -> list:
    """Return a list of (page_number, text) pairs for a PDF, .txt or .md file."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise NotesIndexError(
            f"'{os.path.basename(path)}' is not supported. Use PDF, .txt or .md files."
        )
    if ext == ".pdf":
        try:
            reader = PdfReader(path)
            if reader.is_encrypted:
                raise NotesIndexError(
                    f"'{os.path.basename(path)}' is password-protected. Remove the password and try again."
                )
            return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
        except (PdfReadError, OSError, ValueError) as err:
            raise NotesIndexError(f"Could not read '{os.path.basename(path)}': {err}") from err
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return [(1, f.read())]
    except OSError as err:
        raise NotesIndexError(f"Could not read '{os.path.basename(path)}': {err}") from err


def split_into_chunks(text: str, source: str, page: int) -> list:
    """Split one page of text into overlapping word-window chunks."""
    words = text.split()
    chunks = []
    step = CHUNK_SIZE_WORDS - CHUNK_OVERLAP_WORDS
    for start in range(0, len(words), step):
        piece = " ".join(words[start:start + CHUNK_SIZE_WORDS])
        if len(piece) > 30:  # skip tiny leftovers such as page numbers
            chunks.append(Chunk(text=piece, source=source, page=page, tokens=tokenize(piece)))
        if start + CHUNK_SIZE_WORDS >= len(words):
            break
    return chunks


class NotesIndex:
    """Holds every chunk from the uploaded notes and ranks them with BM25."""

    def __init__(self):
        """Create an empty index."""
        self.chunks = []
        self.files = {}         # file name -> number of pages with text
        self._doc_freq = Counter()
        self._avg_len = 0.0

    def add_file(self, path: str, display_name: str = None) -> int:
        """Read one file, chunk it and add it to the index; returns chunks added."""
        name = display_name or os.path.basename(path)
        pages = read_pages(path)
        new_chunks = []
        pages_with_text = 0
        for page_no, text in pages:
            if text.strip():
                pages_with_text += 1
                new_chunks.extend(split_into_chunks(text, name, page_no))
        if not new_chunks:
            raise NotesIndexError(
                f"No text found in '{name}'. If it is a scanned PDF (photos of pages), "
                "it needs OCR first - try exporting your slides/notes as a text PDF."
            )
        self.chunks.extend(new_chunks)
        self.files[name] = pages_with_text
        self._rebuild_stats()
        return len(new_chunks)

    def _rebuild_stats(self):
        """Recompute document frequencies and average chunk length for BM25."""
        self._doc_freq = Counter()
        for chunk in self.chunks:
            self._doc_freq.update(set(chunk.tokens))
        self._avg_len = sum(len(c.tokens) for c in self.chunks) / max(len(self.chunks), 1)

    def is_empty(self) -> bool:
        """Return True when no notes have been indexed yet."""
        return not self.chunks

    def search(self, query: str, top_k: int = 5) -> list:
        """Return the top_k chunks that best match the query, best first."""
        query_terms = tokenize(query)
        if not query_terms or self.is_empty():
            return []
        n = len(self.chunks)
        scored = []
        for chunk in self.chunks:
            tf = Counter(chunk.tokens)
            length_norm = 1 - BM25_B + BM25_B * len(chunk.tokens) / (self._avg_len or 1)
            score = 0.0
            for term in query_terms:
                if term not in tf:
                    continue
                df = self._doc_freq[term]
                idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
                score += idf * tf[term] * (BM25_K1 + 1) / (tf[term] + BM25_K1 * length_norm)
            if score > 0:
                scored.append((score, chunk))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [chunk for _, chunk in scored[:top_k]]

    def sample_chunks(self, count: int = 6) -> list:
        """Return chunks spread evenly across all notes (used for 'quiz me on everything')."""
        if self.is_empty():
            return []
        step = max(len(self.chunks) // count, 1)
        return self.chunks[::step][:count]

    def summary(self) -> str:
        """Return a one-line description of what is indexed, for the UI."""
        if self.is_empty():
            return "No notes loaded yet."
        files = ", ".join(f"{name} ({pages} pages)" for name, pages in self.files.items())
        return f"Loaded {len(self.files)} file(s), {len(self.chunks)} chunks: {files}"
