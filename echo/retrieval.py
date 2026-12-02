"""Deterministic keyword retrieval with transparent lexical scoring and verbatim excerpts.

Matching is case-insensitive on whole tokens; "quoted phrases" match as exact substrings. Relevance is lexical,
not semantic: a section ranks higher when it matches more distinct query terms, then more occurrences (heading
matches count three times), then by catalogue order. No stemming, synonyms, embeddings or model calls.
If nothing matches, the result is empty and says so; nothing is generated.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .catalogue import AUTHORITY, Catalogue

TOKEN = re.compile(r"[a-z0-9][a-z0-9_.%/-]*[a-z0-9%]|[a-z0-9]")
STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "be", "by", "with", "what",
        "which", "who", "how", "does", "do", "it", "as", "at", "from", "that", "this"}
WINDOW = 110
MAX_WINDOWS = 2


@dataclass
class Hit:
    doc_id: str
    title: str
    heading: str
    section_index: int
    authority: str
    authority_class: str
    lifecycle: str
    distinct_terms: int
    occurrences: int
    matched: dict
    excerpts: list[str]
    citation: dict


@dataclass
class SearchResult:
    query: str
    terms: list[str]
    phrases: list[str]
    hits: list[Hit] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    note: str = "Lexical keyword match over a fixed snapshot; not semantic understanding and not exhaustive."

    @property
    def no_match(self) -> bool:
        return not self.hits


def parse_query(q: str) -> tuple[list[str], list[str]]:
    phrases = [p.strip().lower() for p in re.findall(r'"([^"]+)"', q or "") if p.strip()]
    rest = re.sub(r'"[^"]*"', " ", q or "").lower()
    terms = []
    for t in TOKEN.findall(rest):
        t = t.strip(".")
        if t and t not in STOP and t not in terms:
            terms.append(t)
    return terms, phrases


def _count(text: str, term: str) -> int:
    return len(re.findall(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text.lower()))


def _excerpts(text: str, needles: list[str]) -> list[str]:
    low, spans = text.lower(), []
    for n in needles:
        for m in re.finditer(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])" if " " not in n else re.escape(n), low):
            s, e = max(0, m.start() - WINDOW), min(len(text), m.end() + WINDOW)
            if not any(s < pe and e > ps for ps, pe in spans):
                spans.append((s, e))
            break
        if len(spans) >= MAX_WINDOWS:
            break
    return [("…" if s > 0 else "") + text[s:e] + ("…" if e < len(text) else "") for s, e in sorted(spans)]


def search(cat: Catalogue, query: str, limit: int = 10, doc_ids: set[str] | None = None,
           authorities: set[str] | None = None) -> SearchResult:
    terms, phrases = parse_query(query)
    res = SearchResult(query, terms, phrases)
    needles = phrases + terms
    if not needles:
        return res
    found: set[str] = set()
    hits = []
    order = {d: i for i, d in enumerate(cat.docs)}
    for doc in cat.usable():
        if doc_ids and doc.doc_id not in doc_ids:
            continue
        if authorities and doc.meta["authority"] not in authorities:
            continue
        for sec in doc.sections:
            matched = {}
            for n in needles:
                c = (sec.text.lower().count(n) + 3 * sec.heading.lower().count(n)) if n in phrases \
                    else _count(sec.text, n) + 3 * _count(sec.heading, n)
                if c:
                    matched[n] = c
            if not matched:
                continue
            found |= set(matched)
            a = doc.meta["authority"]
            hits.append(Hit(doc.doc_id, doc.meta["title"], sec.heading, sec.index, a, AUTHORITY[a][0],
                            doc.meta["lifecycle"], len(matched), sum(matched.values()), matched,
                            _excerpts(sec.text, [n for n in needles if n in matched]) or [sec.heading],
                            doc.citation() | {"section": sec.heading}))
    hits.sort(key=lambda h: (-h.distinct_terms, -h.occurrences, order[h.doc_id], h.section_index))
    res.hits = hits[:limit]
    res.missing = [n for n in needles if n not in found]
    return res
