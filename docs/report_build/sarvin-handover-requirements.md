# Sarvin handover requirements (email)

**From:** Sarvin  
**To:** Capstone team  
**Context:** End-of-term handover for Fuse / TimelyRAG  
**Captured:** 2026-12-15 (America/Vancouver) from Frank’s chat paste

---

Hi everyone,

Thank you for all the work this term. It has been a pleasure watching this come together, and the progress since September has been genuinely impressive.

Two things as we head into the last stretch.

When is the final presentation? I would like to attend, so let me know the date and I will block it.

What we would like at handover. Nothing beyond what you are already building, just collected in one place so Fuse can pick it up afterwards:

**Code.** Everything merged into the main branch, with a README covering how to set it up and run it.

**Final report.** Alongside the results, the practical findings:

- Which sources worked for automated ingestion, which needed manual download, and which were excluded and why
- The approach you took for crawling, classification, chunking and retrieval, and why you chose each
- What you tried that did not work. That is genuinely useful to us.
- How you evaluated the system and what the results were

**Tools and services.** A list of what the system depends on, including which models you used for embeddings and generation.

**Frontend deployed.** The Streamlit app running somewhere we can open, not just locally. If that needs hosting on our side, tell me now and I will sort it.

**Data.** The documents you collected in the OneDrive folder as well as Blob, so Rob and Bryan can see them.

Let me know the presentation date and whether any of the above is a problem.

Thanks again for everything,  
Sarvin

---

## Checklist mapping (for final report / ops)

| Sarvin ask | Report / ops home | Evidence already in Steps 1–3 |
| --- | --- | --- |
| Sources: automated / manual / excluded + why | **Report §3 Sources** | `stats/reconciled_sources.csv` (16 auto / 0 manual-only / 4 excluded / 29 not used) |
| Approach: crawl, classification, chunking, retrieval + why | **Report §4 Approach and Rationale** | `repo_findings.md` §§4–8 |
| What did not work | **Report §5 What Didn't Work** | orphans, Qdrant→SQL vectors, Streamlit Cloud→Render, deadline miss, legacy crawler (`repo_findings.md` §§10–11) |
| Evaluation method + results | **Report §6 Evaluation** (+ Results) | Frank Q021–40 Hit@5 0.800 / nDCG@5 0.584; Anahid Q1–20 verified flags |
| Tools/services + embedding & generation models | **Report §7 Tools and Services** | Azure SQL VECTOR; `text-embedding-3-small`@1536; `gpt-4o-mini`; Render/ODBC; OpenAI |
| Presentation date | **Ops** (not LaTeX) | `[NEED: presentation date]` |
| Code merged to main + README | **Ops** / cite README; integrate branch still **`dev`** per prefs | `[NEED: main merge policy vs dev]` if Sarvin insists on `main` |
| Streamlit deployed (openable URL) | **Ops** / Operating notes | Render path documented; `[NEED: live Streamlit URL]` |
| OneDrive + Blob docs for Rob/Bryan | **Ops** / Data handover | Blob `manual-documents` in use; `[NEED: OneDrive + Blob confirmation]` |
