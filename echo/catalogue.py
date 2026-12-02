"""Versioned knowledge catalogue: provenance, integrity verification and sectioning of snapshot documents."""

from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]

# Authority types and the four reporting classes the owner asked to keep distinct.
AUTHORITY = {
    "implemented_policy": ("Implemented policy", "Governs implemented behaviour (Chord policy JSON)."),
    "implemented_specification": ("Implemented policy", "Describes implemented behaviour of shipped code."),
    "proposed_design": ("Proposed operating model / design", "A proposal; not implemented in the organisation."),
    "historical_record": ("Historical information", "Original intent or past decisions; may not reflect current state."),
    "executed_evidence": ("Executed test evidence", "Results of tests or checks that were actually run."),
    "qualitative_assessment": ("Qualitative assessment", "Subjective review; not executed evidence."),
    "context_index": ("Context index (living)", "Shared status summary; can lag behind newer evidence."),
    "operating_protocol": ("Operating protocol", "How collaborators work; not business evidence."),
    "enterprise_context": ("Enterprise context (synthetic)", "Fictional company assumptions."),
    "reported_claim": ("Reported, not verified", "Portfolio or third-party statement not executed by Echo."),
    "public_implemented": ("Implemented (live Chord rules and data)", "Exact bytes the live Chord app uses."),
    "public_guideline": ("Guideline", "Applies implemented policy thresholds; changes nothing in that policy."),
    "public_reference": ("Reference (fictional company)", "Describes the fictional company; targets are illustrative."),
    "public_simulated_change": ("Simulated change", "A simulated version change; its owning role is proposed, not in place."),
}
# Authority hierarchy as written in the master context (quoted verbatim in packs, not paraphrased).
HIERARCHY_SOURCE = ("ccg:handbook", "Finance owns margin exceptions")

OK, MISSING, MISMATCH = "verified", "missing", "hash_mismatch"


@dataclass
class Section:
    doc_id: str
    index: int
    heading: str
    text: str


@dataclass
class Doc:
    meta: dict
    integrity: str
    text: str = ""
    sections: list[Section] = field(default_factory=list)

    @property
    def doc_id(self) -> str:
        return self.meta["doc_id"]

    @property
    def usable(self) -> bool:
        return self.integrity == OK

    def citation(self) -> dict:
        m = self.meta
        return {k: m[k] for k in ("doc_id", "title", "source_branch", "source_commit", "source_path", "sha256",
                                  "snapshot_date", "authority")} | {"authority_class": AUTHORITY[m["authority"]][0]}


@dataclass
class Catalogue:
    snapshot_date: str
    docs: dict[str, Doc]

    def usable(self) -> list[Doc]:
        return [d for d in self.docs.values() if d.usable]

    def integrity_findings(self) -> list[dict]:
        return [{"doc_id": d.doc_id, "source_path": d.meta["source_path"], "status": d.integrity}
                for d in self.docs.values() if not d.usable]


def _html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(style|script)\b.*?</\1>", "", raw)
    raw = re.sub(r"(?is)<h([1-3])[^>]*>(.*?)</h\1>", lambda m: "\n" + "#" * int(m.group(1)) + " "
                 + re.sub(r"<[^>]+>", "", m.group(2)).strip() + "\n", raw)
    raw = re.sub(r"(?i)<(br|/p|/li|/dd|/dt|/div|/section|/article)[^>]*>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    lines = [re.sub(r"[ \t]+", " ", html.unescape(l)).strip() for l in raw.splitlines()]
    return "\n".join(l for l in lines if l)


def display_text(meta: dict, raw: str) -> str:
    return _html_to_text(raw) if meta["file"].endswith(".html") else raw


def split_sections(doc_id: str, text: str, is_json: bool = False) -> list[Section]:
    if is_json:
        return [Section(doc_id, 0, "(whole file)", text)]
    out, heading, buf = [], "(preamble)", []
    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            if any(x.strip() for x in buf):
                out.append(Section(doc_id, len(out), heading, "\n".join(buf).strip()))
            heading, buf = m.group(2).strip(), []
        else:
            buf.append(line)
    if any(x.strip() for x in buf):
        out.append(Section(doc_id, len(out), heading, "\n".join(buf).strip()))
    return out


def load_catalogue(app_dir: Path = APP_DIR) -> Catalogue:
    data = json.loads((app_dir / "catalogue.json").read_text(encoding="utf-8"))
    docs = {}
    for meta in data["documents"]:
        path = app_dir / "snapshot" / meta["file"]
        if not path.exists():
            docs[meta["doc_id"]] = Doc(meta, MISSING)
            continue
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
            docs[meta["doc_id"]] = Doc(meta, MISMATCH)          # content not trusted, not searchable
            continue
        text = display_text(meta, raw.decode("utf-8"))
        docs[meta["doc_id"]] = Doc(meta, OK, text, split_sections(meta["doc_id"], text, meta["file"].endswith(".json")))
    return Catalogue(data["snapshot_date"], docs)
