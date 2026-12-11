"""Echo decision desk (public edition): which company rule applies, in plain language, with its source.

Guided answers come from deterministic rules over the approved public corpus (the commercial policy file and the
quote review guideline). Free search is Echo's lexical keyword matching. No model is called and nothing is generated.
"""
from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation

import streamlit as st

from public_echo import AUTHORITY, CORPUS_VERSION, search

POLICY, GUIDELINE = "ccg:commercial-policy", "ccg:proc:quote-review"
QUESTIONS = ["Who reviews a quote with a low margin?", "Can an unverified partner deliver this job?",
             "Can I send the quote automatically?"]
LABELS = ["Quote review", "Partner eligibility", "Customer commitment"]
SEARCH = "Search another question"
# Kept alive while a source is being inspected, so "Back to my question" restores the question and margin.
DESK_KEYS = ("e_choice", "e_margin", "e_query")
KIND = {  # what kind of evidence a passage is, in the words a colleague needs
    "public_implemented": "Policy (implemented in Chord)", "implemented_policy": "Policy (implemented in Chord)",
    "public_guideline": "Guideline (applies the policy)", "proposed_design": "Proposal (not current practice)",
    "public_simulated_change": "Simulated change (not current practice)",
    "public_reference": "Company reference (fictional)", "executed_evidence": "Test evidence",
}


def topic_for(question: str) -> int | None:
    """Keyword rules, not semantic understanding: map a typed question to one guided topic, or to none."""
    words = set(re.findall(r"[a-z]+", question.lower()))
    if words & {"margin", "profitability"} and words & {"review", "reviews", "reviewer", "approves", "approve", "quote"}:
        return 0
    if words & {"partner", "partners", "supplier"} and words & {"eligible", "eligibility", "verified", "unverified",
                                                                 "qualify", "qualifies"}:
        return 1
    if words & {"quote", "quotes", "customer"} and words & {"send", "sent", "sending", "automatically", "email"}:
        return 2
    return None


def reviewer(margin: Decimal, policy: dict) -> str:
    """The policy's review route for an exact margin: below 15% Executive, below 25% Finance, otherwise Sales."""
    if margin < Decimal(str(policy["executive_below_pct"])):
        return "Executive"
    if margin < Decimal(str(policy["finance_below_pct"])):
        return "Finance"
    return "Sales"


def _inspect(doc_id: str, origin: str, heading: str | None) -> None:
    st.session_state["e_source"] = doc_id
    st.session_state["e_source_origin"] = origin
    st.session_state["e_source_heading"] = heading
    st.session_state["_scroll"] = "e-source-back"


def _back() -> None:
    st.session_state.pop("e_source", None)
    st.session_state.pop("e_source_heading", None)
    st.session_state["_scroll"] = st.session_state.pop("e_source_origin", "e-question")


def source_button(doc_id: str, label: str, key: str, *, heading: str | None = None) -> None:
    origin = f"e-source-{key}"
    with st.container(key=origin):
        st.button(label, key=key, on_click=_inspect, args=(doc_id, origin, heading))


def kind(doc) -> str:
    return KIND.get(doc.meta["authority"], AUTHORITY[doc.meta["authority"]][0])


def readable_policy(doc) -> None:
    p = json.loads(doc.text)
    low, high, target = (p[k] for k in ("executive_below_pct", "finance_below_pct", "margin_target_pct"))
    st.header("Who reviews a quote, and which partners can we use?")
    effective = date.fromisoformat(p["as_of"]).strftime("%d %B %Y")
    st.caption(f"Common Chord Global (fictional) · Commercial policy used by Chord · Effective {effective}")
    st.subheader("Who needs to review my quote?")
    st.write("Gross margin is the share of the customer's price left after paying the delivery partner. Use that "
             "percentage to find the reviewer.")
    st.table([{"Gross margin": f"Below {low}%", "Reviewer": "Executive leadership"},
              {"Gross margin": f"{low}% up to, but below, {high}%", "Reviewer": "Finance"},
              {"Gross margin": f"{high}% or higher", "Reviewer": "Sales"}])
    st.info(f"At {high}% margin, Sales reviews the quote. The company aims for {target}%, so such a quote is still "
            "below target.")
    st.subheader("Which partners can I consider?")
    conditions = (["active in the partner network"] if p["require_active"] else []) + \
                 (["verified by the company"] if p["require_verified"] else []) + \
                 [f"rated at least {p['min_quality']} for quality"]
    st.write("A partner must be " + ", ".join(conditions[:-1]) + ", and " + conditions[-1] + ".")
    if p["duplicate_active_rates"] == "block_affected_partner":
        st.write("If two rates apply to the same partner and service at the same time, that partner is blocked until "
                 "someone resolves which rate applies.")
    order = {"quality_score_desc": "highest quality score first", "cost_per_hour_asc": "lowest hourly cost first",
             "partner_id_asc": "lowest partner ID first"}
    st.write("Among eligible partners, Chord ranks by " + order[p["ranking"][0]] + ". For a tie, it uses "
             + order[p["ranking"][1]] + ". If both still match, it uses " + order[p["ranking"][2]] + ".")
    st.subheader("Can I confirm the price with the customer?")
    if p["require_human_review"]:
        st.write("Wait for the required human review before confirming the price.")
    if not p["external_sending"]:
        st.write("Chord does not send the quote to the customer. Your team handles that step.")
    st.caption(f"Quote currency: {p['currency']}.")
    with st.expander("Technical details: the original policy file"):
        st.caption(f"{CORPUS_VERSION} · {doc.meta['source_path']} · sha256 {doc.meta['sha256'][:16]}")
        st.code(doc.text, language="json")


def guide(cat, idx: int) -> None:
    policy, guideline = cat.docs.get(POLICY), cat.docs.get(GUIDELINE)
    if policy is None or not policy.usable:
        st.warning("The policy file could not be verified, so Echo gives no rule. Check the catalogue in the research "
                   "workspace, or ask the policy owner.")
        return
    p = json.loads(policy.text)
    support = None
    if idx == 0:
        ss = st.session_state
        ss.setdefault("e_margin", 19.09)
        st.caption("Try a sample quote, or enter your own margin. These are fictional examples.")
        cols = st.columns(3)
        for col, label, value in zip(cols, ("10% · high exception", "20% · discounted", "32% · target example"),
                                     (10.0, 20.0, 32.0)):
            col.button(label, key=f"e-preset-{value}", on_click=ss.update, args=({"e_margin": value},))
        margin = st.number_input("Gross margin on this quote (%)", step=0.01, format="%.2f", key="e_margin")
        try:
            exact = Decimal(str(margin)).quantize(Decimal("0.01"))
        except InvalidOperation:
            st.info("Enter a margin to see the reviewer.")
            return
        low, high = p["executive_below_pct"], p["finance_below_pct"]
        answer = f"{reviewer(exact, p)} reviews this quote."
        why = (f"Below {low}% goes to Executive review. From {low}% up to, but below, {high}% goes to Finance. At "
               f"{high}% or above, Sales reviews it. Every quote needs a person to review it.")
        if exact < 0:
            why += " A loss-making quote also requires a business justification."
        fields = ["executive_below_pct", "finance_below_pct", "require_human_review"]
        support = "Who reviews a discounted quote?"
    elif idx == 1:
        answer = "Use a verified partner." if p["require_verified"] else "Verification is optional under this policy."
        why = (f"Verification is one check. The partner must also be active, have a quality score of at least "
               f"{p['min_quality']}, enough capacity and a valid rate for the requested service.")
        fields = ["require_verified", "require_active", "min_quality", "duplicate_active_rates"]
    else:
        answer = "A person must review the quote before a customer commitment."
        why = "The policy requires human review and switches off automatic sending to customers."
        fields = ["require_human_review", "external_sending"]
        support = "What AI assistants may do"
    st.subheader(answer)
    st.write(why)
    with st.container(border=True):
        st.markdown("**Where this rule comes from**")
        st.write(f"{kind(policy)}: Common Chord Global's commercial policy, the file Chord uses to route reviews and "
                 "check partners.")
        source_button(POLICY, "Read the policy in plain English", "inspect_policy")
        if support and guideline is not None and guideline.usable:
            st.write(f"{kind(guideline)}: the quote review guideline, section “{support}”.")
            source_button(GUIDELINE, "Read the quote review guideline", "inspect_guideline", heading=support)
    st.caption("Test evidence is not part of this public document set. Recorded test results for these rules are in "
               "Soundcheck.")
    with st.expander("Technical details: exact policy fields"):
        st.json({k: p[k] for k in fields})
        st.caption(f"{CORPUS_VERSION} · {policy.meta['source_path']} · sha256 {policy.meta['sha256'][:16]}")
    st.download_button("Download this finding",
                       f"# {answer}\n\n{why}\n\nPolicy date: {p['as_of']}\nSource: {CORPUS_VERSION} · "
                       f"{policy.meta['source_path']} · sha256 {policy.meta['sha256']}\n",
                       file_name="echo-finding.md", mime="text/markdown")


def show_source(cat) -> None:
    ss = st.session_state
    doc = cat.docs[ss["e_source"]]
    with st.container(key="e-source-back"):
        st.button("← Back to my question", on_click=_back, key="e_back")
    choice = ss.get("e_choice")
    if choice == SEARCH:
        question = ss.get("e_query", "")
    else:
        question = QUESTIONS[LABELS.index(choice)] if choice in LABELS else ""
    if question:
        st.caption("Your question")
        st.text(question)
        if topic_for(question) == 0 and ss.get("e_margin") is not None:
            st.caption(f"Quote margin: {ss['e_margin']:.2f}%")
    if heading := ss.get("e_source_heading"):
        st.caption(f"Section you opened: {heading}")
    if doc.doc_id == POLICY and doc.usable:
        readable_policy(doc)
        return
    st.header(doc.meta["title"])
    st.caption(f"{kind(doc)} · {CORPUS_VERSION} · {doc.meta['source_path']}")
    if doc.usable:
        st.text(doc.text)
    else:
        st.warning("Source integrity check failed; its content is withheld.")


def show_desk(cat) -> None:
    ss = st.session_state
    for k in DESK_KEYS:
        if k in ss:
            ss[k] = ss[k]
    if ss.get("e_source"):
        show_source(cat)
        return
    st.markdown('<div id="e-question" tabindex="-1"></div>', unsafe_allow_html=True)
    st.title("Which company rule applies?")
    st.write("You're covering a sales account. A colleague needs an answer they can act on. Look up the rule, see why "
             "it applies, and take its source back to your team.")
    st.caption("How to use Echo · Choose a decision or search by keyword. Open a source to check the evidence, "
               "then go back to your question.")
    ss.setdefault("e_choice", LABELS[0])
    st.markdown("**1. Choose a business question · 2. Explore the rule · 3. Inspect the source**")
    choice = st.radio("Choose your business question", LABELS + [SEARCH], key="e_choice",
                      format_func=lambda label: QUESTIONS[LABELS.index(label)] if label in LABELS else label)
    if choice in LABELS:
        idx = LABELS.index(choice)
        st.write(QUESTIONS[idx])
        guide(cat, idx)
    else:
        q = st.text_input("What do you need to know?", placeholder="Who reviews a quote with a low margin?",
                          key="e_query")
        if q.strip():
            idx = topic_for(q)
            if idx is not None:
                st.caption(f"Related policy topic: {LABELS[idx]}. Check its scope against your question.")
                guide(cat, idx)
            hits = search(cat, q, limit=5).hits
            if idx is None:
                st.info("The approved documents do not establish a rule for this question. Inspect the matching "
                        "passages before relying on them." if hits else
                        "No matching passage in this document set. Try different wording or ask the policy owner. "
                        "Nothing is generated.")
            if hits:
                returning_to_hit = ss.get("_scroll", "").startswith("e-source-hit_")
                with st.expander("Search matches in the original documents", expanded=idx is None or returning_to_hit):
                    for i, h in enumerate(hits):
                        st.markdown(f"**{h.title}** · {kind(cat.docs[h.doc_id])}")
                        st.text(" ".join(h.excerpts))
                        source_button(h.doc_id, "Inspect source", f"hit_{i}", heading=h.heading)
    st.caption("Guided answers use fixed rules over checked source files. Free search matches words, not meaning. "
               "No model is called.")
