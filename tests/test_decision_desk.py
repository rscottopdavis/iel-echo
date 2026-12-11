"""Decision desk (2026-12-08): plain-language rule first, reversible source inspection, thresholds, no-match."""
import shutil
from decimal import Decimal
from pathlib import Path

import pytest

import decision_desk as dd
import public_echo as pe

PKG = Path(__file__).resolve().parents[1]
POLICY = {"executive_below_pct": 15, "finance_below_pct": 25}


@pytest.mark.parametrize("margin, who", [("14.99", "Executive"), ("15", "Finance"), ("15.00", "Finance"),
                                         ("24.99", "Finance"), ("25", "Sales"), ("25.00", "Sales"),
                                         ("-1", "Executive")])
def test_thresholds_below_and_at_15_and_25(margin, who):
    assert dd.reviewer(Decimal(margin), POLICY) == who


def test_thresholds_come_from_the_approved_policy_file():
    cat, _, problems = pe.load_public()
    assert not problems and cat.docs[dd.POLICY].usable and cat.docs[dd.GUIDELINE].usable
    import json
    p = json.loads(cat.docs[dd.POLICY].text)
    assert (p["executive_below_pct"], p["finance_below_pct"], p["external_sending"]) == (15, 25, False)


@pytest.mark.parametrize("question, topic", [("Who reviews a quote with a low margin?", 0),
                                             ("Can an unverified partner deliver this job?", 1),
                                             ("Can I send the quote automatically?", 2),
                                             ("helicopter budget", None), ("partner onboarding capacity", None)])
def test_keyword_topics(question, topic):
    assert dd.topic_for(question) == topic


def _app():
    from streamlit.testing.v1 import AppTest
    return AppTest.from_file(str(PKG / "streamlit_app.py"), default_timeout=60).run()


def test_desk_leads_with_decision_and_hides_json_behind_disclosure():
    at = _app()
    assert not at.exception
    assert at.radio[0].value == "Find a rule"
    assert [h.value for h in at.subheader] == ["Finance reviews this quote."]  # default 19.09%
    assert any(e.label.startswith("Technical details") for e in at.expander)
    assert not at.json or all(any(j is e_json for e in at.expander for e_json in e.json) for j in at.json)


@pytest.mark.parametrize("margin, who", [(14.99, "Executive"), (15.0, "Finance"), (24.99, "Finance"), (25.0, "Sales")])
def test_desk_routes_at_the_thresholds(margin, who):
    at = _app()
    at.number_input[0].set_value(margin).run()
    assert [h.value for h in at.subheader] == [f"{who} reviews this quote."]


def test_source_inspection_is_reversible_with_question_and_margin_restored():
    at = _app()
    at.number_input[0].set_value(24.99).run()
    [b for b in at.button if b.label == "Read the policy in plain English"][0].click().run()
    assert [h.value for h in at.header] == ["Who reviews a quote, and which partners can we use?"]
    [b for b in at.button if b.label == "\u2190 Back to my question"][0].click().run()
    assert at.radio(key="e_choice").value == "Quote review" and at.number_input[0].value == 24.99
    at.radio(key="e_choice").set_value(dd.SEARCH).run()
    at.text_input[0].set_value("partner onboarding capacity").run()
    [b for b in at.button if b.label == "Inspect source"][0].click().run()
    [b for b in at.button if b.label == "\u2190 Back to my question"][0].click().run()
    assert at.radio(key="e_choice").value == dd.SEARCH and at.text_input[0].value == "partner onboarding capacity"


def test_source_inspection_returns_to_originating_search_match():
    at = _app()
    at.radio(key="e_choice").set_value(dd.SEARCH).run()
    question = "Who reviews a quote with a low margin?"
    at.text_input(key="e_query").set_value(question).run()
    at.number_input(key="e_margin").set_value(24.99).run()
    hit = at.button(key="hit_1")
    hit.click().run()
    assert not at.exception
    assert question in [entry.value for entry in at.text]
    assert any("Quote margin: 24.99%" == entry.value for entry in at.caption)
    assert any(entry.value.startswith("Section you opened:") for entry in at.caption)
    assert "e-source-back" in at.get("html")[0].proto.body

    at.button(key="e_back").click().run()
    assert not at.exception
    assert at.text_input(key="e_query").value == question
    assert at.number_input(key="e_margin").value == 24.99
    assert at.button(key="hit_1")
    assert "e-source-hit_1" in at.get("html")[0].proto.body
    assert next(item for item in at.expander if item.label.startswith("Search matches")).proto.expanded


def test_free_search_no_match_and_unestablished_rule():
    at = _app()
    at.radio(key="e_choice").set_value(dd.SEARCH).run()
    at.text_input[0].set_value("helicopter budget").run()
    assert any("No matching passage" in i.value for i in at.info)
    at.text_input[0].set_value("partner onboarding capacity").run()
    assert any("do not establish a rule" in i.value for i in at.info)
    assert any("Simulated change (not current practice)" in m.value for m in at.markdown)


def test_missing_policy_evidence_gives_no_rule(tmp_path):
    pkg = tmp_path / "echo"
    shutil.copytree(PKG, pkg, ignore=shutil.ignore_patterns("__pycache__", "tests", ".git"))
    policy = pkg / "knowledge" / "snapshot" / "enterprise" / "policies" / "commercial_policy.json"
    policy.write_text(policy.read_text(encoding="utf-8").replace('"finance_below_pct": 25', '"finance_below_pct": 20'),
                      encoding="utf-8")
    import sys
    from streamlit.testing.v1 import AppTest
    for mod in ("decision_desk", "public_echo", "echo", "echo.catalogue", "echo.packs", "echo.retrieval"):
        sys.modules.pop(mod, None)
    sys.path.insert(0, str(pkg))
    import streamlit as st
    st.cache_resource.clear()  # the app caches the verified corpus per process
    try:
        at = AppTest.from_file(str(pkg / "streamlit_app.py"), default_timeout=60).run()
        assert any("could not be verified" in w.value for w in at.warning)
        assert not [h for h in at.subheader if "reviews this quote" in h.value]
    finally:
        sys.path.remove(str(pkg))
        st.cache_resource.clear()
        for mod in ("decision_desk", "public_echo", "echo", "echo.catalogue", "echo.packs", "echo.retrieval"):
            sys.modules.pop(mod, None)


def test_no_model_or_network_client_in_the_desk():
    text = (PKG / "decision_desk.py").read_text(encoding="utf-8")
    for banned in ("import requests", "urllib", "openai", "anthropic", "ollama", "socket"):
        assert banned not in text


def test_margin_presets_use_existing_rule():
    at = _app()
    for value, who in [(10.0, "Executive"), (20.0, "Finance"), (32.0, "Sales")]:
        at.button(key=f"e-preset-{value}").click().run()
        assert not at.exception
        assert at.number_input(key="e_margin").value == value
        assert any(h.value == f"{who} reviews this quote." for h in at.subheader)
