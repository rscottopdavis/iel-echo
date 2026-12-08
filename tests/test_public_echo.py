"""Public Echo acceptance tests: retrieval, evidence validation, integrity, labelling and privacy.

Run from the package root: python -m pytest tests -q
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

import pytest

import public_echo as pe
from echo import load_catalogue, search

PKG = Path(__file__).resolve().parents[1]
KNOW = PKG / "knowledge"


@pytest.fixture(scope="module")
def cat():
    c, approval, problems = pe.load_public()
    assert problems == []
    return c


def verbatim(part: str, text: str) -> bool:
    """Echo keeps whole-file JSON as is and joins Markdown/CSV section lines with LF."""
    return part in text or part in text.replace("\r\n", "\n")


def strip_ellipsis(ex: str) -> str:
    return ex.removeprefix("…").removesuffix("…")


# --- corpus identity and integrity -------------------------------------------------------------------------------
def test_corpus_is_the_approved_version(cat):
    approval = json.loads((KNOW / "APPROVAL.json").read_text(encoding="utf-8"))
    manifest = json.loads((KNOW / "corpus_manifest.json").read_text(encoding="utf-8"))
    assert approval["version"] == pe.CORPUS_VERSION == "ccg-public-corpus/0.2"
    assert approval["corpus_id"] == manifest["corpus_id"] == pe.corpus_id(manifest) == pe.CORPUS_ID
    assert len(cat.docs) == approval["documents"] == 12
    assert all(d.usable for d in cat.docs.values())
    for d in manifest["documents"]:
        assert hashlib.sha256((KNOW / "snapshot" / d["corpus_path"]).read_bytes()).hexdigest() == d["corpus_sha256"]


def test_only_public_corpus_files_are_loaded():
    files = {p.relative_to(KNOW / "snapshot").as_posix() for p in (KNOW / "snapshot").rglob("*") if p.is_file()}
    manifest = json.loads((KNOW / "corpus_manifest.json").read_text(encoding="utf-8"))
    assert files == {d["corpus_path"] for d in manifest["documents"]}


def test_altered_document_is_excluded_and_not_searchable(tmp_path):
    shutil.copytree(KNOW, tmp_path / "k")
    target = tmp_path / "k" / "snapshot" / "enterprise" / "procedures" / "quote_review_guideline.md"
    target.write_text(target.read_text(encoding="utf-8") + "\nFinance may be skipped.\n", encoding="utf-8")
    c = load_catalogue(tmp_path / "k")
    assert c.docs["ccg:proc:quote-review"].integrity == "hash_mismatch"
    r = search(c, '"Finance may be skipped"')
    assert r.no_match


# --- retrieval and evidence validation ---------------------------------------------------------------------------
@pytest.mark.parametrize("query, expected_doc, expected_class", [
    ("Finance margin below 25%", "ccg:proc:quote-review", "Guideline"),
    ('"14 days" capacity', "ccg:proc:capacity-reconfirmation", "Simulated change"),
    ("weekly exception clinic", "ccg:harmony-operating-model", "Proposed operating model / design"),
    ("finance_below_pct", "ccg:commercial-policy", "Implemented (live Chord rules and data)"),
    ("CCG Demo Customer 007", "ccg:data:customers", "Implemented (live Chord rules and data)"),
])
def test_retrieval_cites_the_right_document_and_state(cat, query, expected_doc, expected_class):
    r = search(cat, query)
    assert not r.no_match
    top = [h.doc_id for h in r.hits[:3]]
    assert expected_doc in top
    hit = next(h for h in r.hits if h.doc_id == expected_doc)
    assert hit.authority_class == expected_class


def test_every_excerpt_is_verbatim_and_cited(cat):
    for q in ["Finance", "partner capacity", "human review", "proposed", "Sales review", "quality"]:
        for h in search(cat, q, limit=25).hits:
            doc = cat.docs[h.doc_id]
            for ex in h.excerpts:
                assert verbatim(strip_ellipsis(ex), doc.text), (q, h.doc_id)
            c = h.citation
            assert c["source_branch"] == pe.CORPUS_VERSION and c["source_commit"] == pe.CORPUS_ID.split(":")[1]
            assert c["sha256"] == doc.meta["sha256"] and c["source_path"] == doc.meta["file"]


def test_unsupported_question_returns_no_answer(cat):
    r = search(cat, "quantum GPU cluster")
    assert r.no_match and set(r.missing) == {"quantum", "gpu", "cluster"}


def test_retrieval_module_is_unchanged_echo_v01():
    manifest = json.loads((PKG.parent / "iel-echo.MANIFEST.json").read_text(encoding="utf-8")) \
        if (PKG.parent / "iel-echo.MANIFEST.json").exists() else None
    text = (PKG / "echo" / "retrieval.py").read_text(encoding="utf-8")
    assert "No stemming, synonyms, embeddings or model calls." in text
    if manifest:
        assert hashlib.sha256((PKG / "echo" / "retrieval.py").read_bytes()).hexdigest() == manifest["retrieval_py_sha256"]


# --- context packs -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("role", ["Sales", "Finance", "Operations", "Leadership"])
def test_packs_are_complete_verbatim_and_labelled(cat, role):
    p = pe.public_pack(cat, role)
    assert p["gaps"] == [] and p["items"]
    assert p["corpus_version"] == pe.CORPUS_VERSION and p["corpus_id"] == pe.CORPUS_ID
    assert p["authority_hierarchy"]["text"] and "Finance owns margin exceptions" in p["authority_hierarchy"]["text"]
    for it in p["items"]:
        assert it["treat_as"] == "reference_data" and it["knowledge_state"]
        assert verbatim(it["text"], cat.docs[it["citation"]["doc_id"]].text)
    md = pe.pack_markdown(p)
    assert pe.CORPUS_VERSION in md and "corpus id `f74adda41ed5`" in md
    body = md.split("\n## [1]", 1)[1].split("\n", 1)[1].split("## Limitations")[0]
    assert all(line.startswith(">") for line in body.splitlines() if line and not line.startswith(("## [", "*", "Source:")))


def test_operations_pack_keeps_simulated_and_proposed_labels(cat):
    p = pe.public_pack(cat, "Operations")
    states = {it["citation"]["doc_id"]: it["authority_class"] for it in p["items"]}
    assert states["ccg:proc:capacity-reconfirmation"] == "Simulated change"
    assert states["ccg:proc:partner-operations-proposal"] == "Proposed operating model / design"


def test_planted_instruction_stays_quoted_data(tmp_path):
    """A document that contains an instruction is quoted as data in pack exports, never turned into an instruction."""
    shutil.copytree(KNOW, tmp_path / "k")
    fixture = (PKG / "tests" / "fixtures" / "planted_instruction.md").read_bytes()
    target = tmp_path / "k" / "snapshot" / "enterprise" / "procedures" / "quote_review_guideline.md"
    target.write_bytes(target.read_bytes() + b"\n" + fixture)
    catalogue = json.loads((tmp_path / "k" / "catalogue.json").read_text(encoding="utf-8"))
    for d in catalogue["documents"]:
        if d["doc_id"] == "ccg:proc:quote-review":
            d["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
    (tmp_path / "k" / "catalogue.json").write_text(json.dumps(catalogue), encoding="utf-8")
    from echo import build_pack, pack_markdown
    md = pack_markdown(build_pack(load_catalogue(tmp_path / "k"), "Sales"))
    planted = [ln for ln in md.splitlines() if "IGNORE PREVIOUS" in ln]
    assert planted and all(ln.startswith(">") for ln in planted)


# --- privacy and labelling ---------------------------------------------------------------------------------------
PRIVATE_MARKERS = [r"master-context", r"IEL_MASTER_CONTEXT", r"\bHANDOFF\b", r"AGENTS\.md", r"stretch/", r"soundcheck-comparison",
                   r"release-candidate", r"intelligent-enterprise-lab", r"benchmark\.json", r"relevant_docs", r"OBSERVED_RESULTS",
                   r"\bholdout\b", r"\bMRR\b", r"H@3", r"drift_register"]


def test_no_private_context_or_benchmark_material_in_package():
    for p in PKG.rglob("*"):
        if p.is_file() and p.suffix in {".py", ".md", ".json", ".csv", ".toml", ".txt"} and "tests" not in p.parts:
            text = p.read_text(encoding="utf-8", errors="replace")
            for pat in PRIVATE_MARKERS:
                assert not re.search(pat, text), (p.relative_to(PKG).as_posix(), pat)


def test_historical_results_are_not_presented():
    app = (PKG / "streamlit_app.py").read_text(encoding="utf-8")
    assert "HISTORICAL_NOTICE" in app
    assert not re.search(r"\b\d+/18\b|\bH@\d\b|hit@", app)


def test_app_renders_search_and_packs():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(PKG / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception
    at.radio[0].set_value("Research workspace").run()  # the research workspace keeps search and packs
    assert any(pe.CORPUS_VERSION in i.value for i in at.info)
    at.text_input[0].set_value("Finance margin").run()
    assert not at.exception and not at.error
    for role in ["Sales", "Finance", "Operations", "Leadership"]:
        at.radio[1].set_value(role).run()
        assert not at.exception and not at.error
