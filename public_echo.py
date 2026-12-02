"""Public Echo — configuration over the vendored Echo v0.1 modules (echo/).

The knowledge base is the owner-approved public corpus ccg-public-corpus/0.2 only (knowledge/). Retrieval is Echo
v0.1's lexical search (echo/retrieval.py, byte-identical to the private source). Packs use Echo v0.1's pack
builder with public role selectors. Every citation names the corpus version and the document's knowledge state.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from echo import AUTHORITY, ROLES, build_pack, load_catalogue, pack_json, pack_markdown, search  # noqa: F401

HERE = Path(__file__).resolve().parent
KNOWLEDGE = HERE / "knowledge"
CORPUS_VERSION = "ccg-public-corpus/0.2"
CORPUS_ID = "sha256:f74adda41ed538d7"
PUBLIC_LIMITATIONS = [
    f"Fixed, owner-approved public corpus {CORPUS_VERSION} ({CORPUS_ID}); nothing newer is reflected.",
    "Selections are curated, not complete.",
    "Proposed designs and simulated changes are not current practice; guidelines change nothing in policy.",
    "Common Chord Global is fictional; every record is synthetic.",
]
HISTORICAL_NOTICE = ("Historical Echo evaluation results were measured on a private project corpus. They are not "
                     "results on this public corpus and are not shown here.")


def corpus_id(manifest: dict) -> str:
    return "sha256:" + hashlib.sha256("".join(f"{d['corpus_path']}:{d['corpus_sha256']};" for d in sorted(
        manifest["documents"], key=lambda d: d["corpus_path"])).encode()).hexdigest()[:16]


def load_public():
    """Catalogue (hash-verified per file by Echo's loader) plus the approval record and corpus manifest."""
    cat = load_catalogue(KNOWLEDGE)
    approval = json.loads((KNOWLEDGE / "APPROVAL.json").read_text(encoding="utf-8"))
    manifest = json.loads((KNOWLEDGE / "corpus_manifest.json").read_text(encoding="utf-8"))
    problems = []
    if approval.get("version") != CORPUS_VERSION or approval.get("corpus_id") != CORPUS_ID:
        problems.append("approval record does not match the expected corpus version")
    if corpus_id(manifest) != CORPUS_ID:
        problems.append("corpus manifest does not reproduce the approved corpus id")
    return cat, approval, problems


def public_pack(cat, role: str) -> dict:
    pack = build_pack(cat, role)
    pack["corpus_version"], pack["corpus_id"] = CORPUS_VERSION, CORPUS_ID
    pack["limitations"] = PUBLIC_LIMITATIONS
    for it in pack["items"]:
        it["knowledge_state"] = cat.docs[it["citation"]["doc_id"]].meta["knowledge_state"]
    return pack
