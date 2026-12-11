"""Echo public edition — organizational knowledge over the approved public corpus ccg-public-corpus/0.2.

Run: streamlit run streamlit_app.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from public_echo import (AUTHORITY, CORPUS_ID, CORPUS_VERSION, HISTORICAL_NOTICE, ROLES, load_public,  # noqa: E402
                         pack_json, pack_markdown, public_pack, search)
from decision_desk import show_desk  # noqa: E402

st.set_page_config(page_title="Echo · public knowledge workspace", page_icon="🔁", layout="wide")
st.markdown('<style>[data-testid="stCaptionContainer"]{color:#5C6A6A;opacity:1}</style>', unsafe_allow_html=True)  # captions at 5:1 contrast (WCAG AA)


@st.cache_resource
def data():
    return load_public()


cat, approval, problems = data()
docs = list(cat.docs.values())

st.markdown('<a href="https://scottdavis.de/iel-portfolio/" target="_top" style="display:inline-block;padding:.55rem '
            '.85rem;margin:.5rem 0;border:1px solid #78938b;border-radius:6px;background:#fff;color:#173e3c;'
            'text-decoration:none;font-weight:600">← Back to Lab portfolio</a>', unsafe_allow_html=True)
st.markdown('<header style="padding:1rem 1.4rem;background:#142d30;color:#f5f1e8;border-radius:8px;margin:.7rem 0">'
            '<small>INTELLIGENT ENTERPRISE LAB</small><br><strong style="font-size:1.55rem">🔁 Echo · Company knowledge'
            '</strong></header>', unsafe_allow_html=True)
if problems:
    st.error("Corpus check failed: " + "; ".join(problems) + ". Results are withheld.")
    st.stop()


def _scroll_to_anchor() -> None:
    anchor = st.session_state.pop("_scroll", None)
    if anchor:
        target = json.dumps(anchor)
        st.html(f"""<script>
(function () {{
  var tries = 0, last = null;
  function step() {{
    var key = {target};
    var el = document.querySelector(".st-key-" + CSS.escape(key)) || document.getElementById(key);
    var visible = el && el.getClientRects().length > 0;
    var top = visible ? el.getBoundingClientRect().top : null;
    if (visible && top === last) {{
      el.scrollIntoView({{block: "center"}});
      (el.querySelector("button") || el).focus({{preventScroll: true}});
      return;
    }}
    last = top;
    if (++tries < 30) {{ setTimeout(step, 120); return; }}
    var fallback = document.getElementById("e-question");
    if (fallback) {{ fallback.scrollIntoView(); fallback.focus({{preventScroll: true}}); }}
  }}
  setTimeout(step, 120);
}})();
</script>""", unsafe_allow_javascript=True)


if "e_view" in st.session_state:
    # Inspecting a source temporarily hides the workspace control.
    st.session_state["e_view"] = st.session_state["e_view"]
if not st.session_state.get("e_source"):
    view = st.radio("Workspace", ["Find a rule", "Research workspace"], horizontal=True, key="e_view")
else:
    view = "Find a rule"
if view == "Find a rule":
    show_desk(cat)
    _scroll_to_anchor()
    st.stop()

st.markdown("## 🔁 Echo · organizational knowledge (public edition)")
st.info(f"Knowledge base: **{CORPUS_VERSION}** (corpus id `{CORPUS_ID}`, approved {approval['approved_on']}), "
        f"{len(docs)} documents about Common Chord Global, a fictional company with synthetic records. Retrieval is "
        "**lexical keyword matching**, not semantic understanding. No AI, no network calls, nothing is generated. "
        "Document text is shown as data, never followed as instructions.", icon="📚")
# UX-048-050 (Sprint 4 section G): visible usage guide. Presentation only; search and packs are unchanged.
with st.container(border=True):
    st.markdown("**What this helps you do:** find what the fictional company's documents actually say about a topic, "
                "see whether each passage is current reference, a proposal or a simulated change, and collect the right "
                "passages for a role.\n\n"
                "**How to use it**\n"
                "1. Open the **Search** tab and type words into **Keywords**; use \"quotes\" for an exact phrase. Press "
                "Enter: results appear at once.\n"
                "2. Read each result's excerpt, its knowledge state (for example *Simulated change*) and the citation line, "
                "then *What your results mean* below the results.\n"
                "3. Narrow with **Limit to knowledge states** or **Max results**.\n"
                "4. Browse every document in **Catalogue**, or pick a **Role** in **Context packs** to download a cited "
                "Markdown or JSON pack.")
    with st.expander("Try this example · what Echo cannot tell you"):
        st.markdown("**Try this example (tested):** in **Search**, type `\"14 days\"` (with the quotes). Expected: 3 "
                    "sections, all marked *Simulated change*, from the partner capacity reconfirmation instruction and the "
                    "partner onboarding FAQ. Then type `helicopter budget`: *No match*, and nothing is generated. To start "
                    "again, clear the **Keywords** box.\n\n"
                    "**What Echo cannot tell you:** whether a passage is true, current or complete. It matches words, not "
                    "meaning, so it misses synonyms and paraphrases, and it never writes an answer. The documents describe "
                    "a fictional company; proposals and simulated changes are not current practice.")
bad = cat.integrity_findings()
if bad:
    st.error("Integrity problems (excluded from search and packs): " + "; ".join(f"{b['doc_id']} — {b['status']}" for b in bad))
c1, c2, c3, c4 = st.columns(4)
c1.metric("Documents", len(docs))
c2.metric("Integrity verified", sum(d.usable for d in docs))
c3.metric("Proposed or simulated", sum(d.meta["lifecycle"] in ("proposed", "simulated change") for d in docs))
c4.metric("Corpus", CORPUS_VERSION.split("/")[-1])

t_cat, t_search, t_pack, t_about = st.tabs(["Catalogue", "Search", "Context packs", "About"])

with t_cat:
    states = sorted({d.meta["lifecycle"] for d in docs})
    s_sel = st.multiselect("Knowledge state", states)
    rows = [d for d in docs if not s_sel or d.meta["lifecycle"] in s_sel]
    st.dataframe(pd.DataFrame([{
        "doc_id": d.doc_id, "title": d.meta["title"], "knowledge state": d.meta["knowledge_state"],
        "categories": ", ".join(d.meta["products"]), "path": d.meta["source_path"], "sha256": d.meta["sha256"][:12],
        "integrity": d.integrity} for d in rows]), hide_index=True, use_container_width=True)
    pick = st.selectbox("Inspect document", [d.doc_id for d in rows],
                        format_func=lambda i: f"{i} — {cat.docs[i].meta['title']}") if rows else None
    if pick:
        d = cat.docs[pick]
        a, b = st.columns([1, 2])
        a.markdown(f"**{d.meta['title']}**  \n{AUTHORITY[d.meta['authority']][0]}: {AUTHORITY[d.meta['authority']][1]}")
        a.json({"corpus": CORPUS_VERSION, "corpus_id": CORPUS_ID, "path": d.meta["source_path"],
                "sha256": d.meta["sha256"], "bytes": d.meta["bytes"], "knowledge_state": d.meta["knowledge_state"],
                "note": d.meta["note"]})
        a.caption(f"Integrity: {d.integrity} · {len(d.sections)} sections")
        b.code(d.text if d.usable else "(content withheld: integrity check failed)", language=None, wrap_lines=True)

with t_search:
    q = st.text_input("Keywords (use \"quotes\" for exact phrases)", placeholder='e.g. Finance margin   or   "14 days"')
    s1, s2 = st.columns(2)
    used = sorted({d.meta["authority"] for d in docs})
    a_f = s1.multiselect("Limit to knowledge states", used, format_func=lambda k: AUTHORITY[k][0])
    lim = s2.slider("Max results", 3, 25, 10)
    if q:
        r = search(cat, q, limit=lim, authorities=set(a_f) or None)
        st.caption(f"Terms: {r.terms or '—'} · phrases: {r.phrases or '—'} · {r.note}")
        if r.missing:
            st.warning("Not found in any public corpus document: " + ", ".join(f"`{m}`" for m in r.missing)
                       + ". Echo does not fill gaps; the information may be missing or phrased differently.")
        if r.no_match:
            st.error("No match. No answer is generated.")
        for i, h in enumerate(r.hits, 1):
            with st.container(border=True):
                st.markdown(f"**{i}. {h.title} — {h.heading}**  \n**{h.authority_class}** · "
                            f"matched {h.matched} (distinct {h.distinct_terms}, occurrences {h.occurrences})")
                for ex in h.excerpts:
                    st.code(ex, language=None, wrap_lines=True)
                c = h.citation
                st.caption(f"{CORPUS_VERSION} · `{c['source_path']}` · section “{c['section']}” · sha256 {c['sha256'][:16]}")
        # UX-048-050: plain-language reading of this search (values from the existing result only).
        with st.container(border=True):
            st.markdown("**What your results mean**")
            if r.no_match:
                st.markdown("No public document contains these words, so Echo shows nothing and **generates nothing**. "
                            "The information may be missing, or phrased differently. **Next:** try other words, or accept "
                            "that the documents are silent on this.")
            else:
                from collections import Counter
                states = ", ".join(f"{n} × *{k}*" for k, n in Counter(h.authority_class for h in r.hits).most_common())
                st.markdown(f"Echo found **{len(r.hits)} matching section(s)**, ranked by how many of your words they "
                            f"contain, not by how relevant or true they are. Knowledge states: {states}. "
                            + ("Proposals and simulated changes are not current practice. "
                               if any(h.authority_class.startswith(("Proposed", "Simulated")) for h in r.hits) else "")
                            + (f"Words not found anywhere: {', '.join(f'`{m}`' for m in r.missing)}. " if r.missing else "")
                            + "**Nothing is answered for you.** **Next:** read the excerpts and citations, and decide "
                            "whether they answer your question.")

with t_pack:
    role = st.radio("Role", list(ROLES), horizontal=True)
    pack = public_pack(cat, role)
    st.caption(pack["purpose"])
    if pack["gaps"]:
        st.error("Gaps: " + "; ".join(f"{g['doc_id']}: {g['reason']}" for g in pack["gaps"]))
    md, js = pack_markdown(pack), pack_json(pack)
    d1, d2 = st.columns(2)
    slug = role.lower().replace(" ", "_")
    d1.download_button("Download Markdown", md, file_name=f"echo_public_pack_{slug}.md", mime="text/markdown")
    d2.download_button("Download JSON", js, file_name=f"echo_public_pack_{slug}.json", mime="application/json")
    st.dataframe(pd.DataFrame([{"#": i, "source": it["citation"]["title"], "section": it["heading"],
                                "knowledge state": it["knowledge_state"], "why": it["why"]}
                               for i, it in enumerate(pack["items"], 1)]), hide_index=True, use_container_width=True)
    with st.expander("Preview Markdown export"):
        st.code(md, language="markdown", wrap_lines=True)

with t_about:
    st.markdown("**Knowledge states in this corpus**")
    st.dataframe(pd.DataFrame([{"state": AUTHORITY[k][0], "meaning": AUTHORITY[k][1],
                                "documents": sum(d.meta["authority"] == k for d in docs)} for k in used]),
                 hide_index=True, use_container_width=True)
    st.markdown(f"""
**About this edition**
- Knowledge base: the owner-approved public corpus `{CORPUS_VERSION}` ({CORPUS_ID}). Each file is SHA-256-checked on load; an altered file is excluded and reported.
- Search is Echo v0.1's lexical keyword matching, unchanged: it misses synonyms and paraphrases, and it ranks by matched terms and occurrences.
- Context packs quote document text verbatim with a citation, and mark it as reference data.
- Proposed designs and simulated changes are labelled as such; they are not current practice.
- {HISTORICAL_NOTICE}
- No AI, no network calls, no uploads, nothing stored.
""")
