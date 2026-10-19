"""Shared Fuse teal/slate chrome for the V2G Streamlit UI."""

from __future__ import annotations

import streamlit as st

from db import db_exists, default_db_path

# Energy palette — teal + slate (not purple / cream / terracotta)
TEAL = "#0F766E"
TEAL_BRIGHT = "#14B8A6"
SLATE_900 = "#0F172A"
SLATE_600 = "#475569"
SLATE_400 = "#94A3B8"
CHART_COLORS = [
    "#0F766E",
    "#0EA5A4",
    "#334155",
    "#F59E0B",
    "#64748B",
    "#0369A1",
    "#78716C",
]


def apply_page_config(page_title: str = "V2G Intelligence") -> None:
    st.set_page_config(
        page_title=page_title,
        page_icon=None,
        layout="wide",
        initial_sidebar_state="expanded",
    )


def inject_css() -> None:
    st.markdown(
        f"""
        <style>
          .stApp {{
            background:
              radial-gradient(1200px 600px at 10% -10%, rgba(20,184,166,0.16), transparent 55%),
              radial-gradient(900px 500px at 100% 0%, rgba(15,23,42,0.08), transparent 50%),
              linear-gradient(165deg, #F1F5F9 0%, #E8EEF4 42%, #EDF7F5 100%);
          }}
          .block-container {{
            padding-top: 1.15rem;
            padding-bottom: 2.5rem;
            max-width: 920px;
          }}
          /* Dashboard charts need a bit more width */
          .main:has([data-testid="stMetricValue"]) .block-container {{
            max-width: 1180px;
          }}
          h1, h2, h3 {{
            color: {SLATE_900};
            font-weight: 650;
            letter-spacing: -0.025em;
          }}
          div[data-testid="stMetricValue"] {{
            font-size: 1.45rem;
            color: {SLATE_900};
          }}
          div[data-testid="stMetricLabel"] {{
            color: {SLATE_600};
          }}
          section[data-testid="stSidebar"] {{
            background:
              radial-gradient(480px 280px at 20% -10%, rgba(20,184,166,0.28), transparent 60%),
              radial-gradient(360px 220px at 110% 30%, rgba(15,118,110,0.22), transparent 55%),
              linear-gradient(185deg, #0B1220 0%, #0F172A 42%, #134E4A 100%);
          }}
          section[data-testid="stSidebar"] * {{
            color: #E2E8F0 !important;
          }}
          section[data-testid="stSidebar"] a {{
            color: #99F6E4 !important;
          }}
          section[data-testid="stSidebar"] [data-testid="stCaption"] {{
            color: #94A3B8 !important;
            line-height: 1.45;
          }}
          .v2g-dash-hero {{
            margin: 0 0 1.35rem 0;
            padding: 1.45rem 1.55rem 1.5rem 1.55rem;
            border-radius: 10px;
            background:
              radial-gradient(700px 240px at 8% 0%, rgba(20,184,166,0.35), transparent 55%),
              radial-gradient(520px 200px at 95% 20%, rgba(3,105,161,0.18), transparent 50%),
              linear-gradient(135deg, #0F172A 0%, #134E4A 58%, #0F766E 100%);
            color: #F8FAFC;
            box-shadow: 0 10px 28px rgba(15, 23, 42, 0.18);
          }}
          .v2g-dash-hero .v2g-brand {{
            color: #99F6E4;
            margin-bottom: 0.45rem;
          }}
          .v2g-dash-hero-title {{
            font-size: clamp(1.7rem, 3vw, 2.2rem);
            font-weight: 700;
            letter-spacing: -0.03em;
            line-height: 1.12;
            margin: 0 0 0.45rem 0;
            color: #F8FAFC;
          }}
          .v2g-dash-hero-title span {{
            color: #5EEAD4;
          }}
          .v2g-dash-hero-sub {{
            margin: 0;
            max-width: 48ch;
            color: #CBD5E1;
            font-size: 1.02rem;
            line-height: 1.45;
          }}
          /* Ask empty-state example buttons — plain, full-width, no pill soup */
          div[data-testid="stVerticalBlock"] > div:has(> div > button[kind="secondary"]) button {{
            text-align: left;
            justify-content: flex-start;
            border: 1px solid rgba(15,118,110,0.28);
            background: rgba(255,255,255,0.78);
            color: {SLATE_900};
            border-radius: 6px;
            font-weight: 500;
            transition: border-color 0.15s ease, background 0.15s ease;
          }}
          div[data-testid="stVerticalBlock"] > div:has(> div > button[kind="secondary"]) button:hover {{
            border-color: {TEAL};
            background: rgba(255,255,255,0.95);
          }}
          .v2g-muted {{
            color: {SLATE_600};
            font-size: 0.98rem;
            margin-top: -0.35rem;
            margin-bottom: 1rem;
            max-width: 58ch;
          }}
          .v2g-brand {{
            font-size: 0.85rem;
            letter-spacing: 0.14em;
            text-transform: uppercase;
            color: {TEAL};
            font-weight: 700;
            margin-bottom: 0.35rem;
          }}
          /* Ask empty state — brand is the hero signal */
          .v2g-hero-brand {{
            font-size: clamp(1.65rem, 3.2vw, 2.15rem);
            font-weight: 700;
            letter-spacing: -0.03em;
            color: {SLATE_900};
            margin: 0.35rem 0 0.2rem 0;
            line-height: 1.15;
          }}
          .v2g-hero-brand span {{
            color: {TEAL};
          }}
          .v2g-hero-sub {{
            color: {SLATE_600};
            font-size: 1.05rem;
            max-width: 42ch;
            margin: 0.35rem 0 1.35rem 0;
            line-height: 1.45;
          }}
          .v2g-brand + h1 {{
            margin-top: 0.15rem;
          }}
          .v2g-kpi-note {{
            color: {SLATE_400};
            font-size: 0.85rem;
          }}
          .v2g-tag {{
            display: inline-block;
            background: rgba(15,118,110,0.12);
            color: {TEAL};
            border: 1px solid rgba(15,118,110,0.25);
            border-radius: 4px;
            padding: 0.15rem 0.45rem;
            margin: 0.15rem 0.25rem 0.15rem 0;
            font-size: 0.82rem;
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
          }}
          .v2g-date-chip {{
            display: inline-block;
            background: rgba(15,23,42,0.05);
            color: {SLATE_600};
            border: 1px solid rgba(148,163,184,0.45);
            border-radius: 4px;
            padding: 0.12rem 0.4rem;
            margin: 0.12rem 0.3rem 0.12rem 0;
            font-size: 0.78rem;
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            white-space: nowrap;
          }}
          .v2g-date-chip.v2g-date-warn {{
            background: rgba(245,158,11,0.12);
            border-color: rgba(245,158,11,0.4);
            color: #92400E;
          }}
          .v2g-answer {{
            max-width: 72ch;
            color: {SLATE_900};
            font-size: 1.05rem;
            line-height: 1.65;
            margin: 0.35rem 0 0.85rem 0;
          }}
          .v2g-answer p {{
            margin: 0 0 0.65rem 0;
          }}
          .v2g-sources-head {{
            font-size: 1.05rem;
            font-weight: 650;
            color: {SLATE_900};
            letter-spacing: -0.02em;
            margin: 1.1rem 0 0.35rem 0;
          }}
          .v2g-source-row {{
            padding: 0.9rem 0 0.95rem 0;
            border-bottom: 1px solid rgba(148,163,184,0.4);
          }}
          .v2g-source-row:last-child {{
            border-bottom: none;
          }}
          .v2g-source-row.v2g-expired {{
            opacity: 0.72;
          }}
          .v2g-cite {{
            display: inline;
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-weight: 700;
            color: {TEAL};
            font-size: 0.92em;
          }}
          .v2g-source-row .v2g-cite {{
            display: inline-block;
            margin-right: 0.4rem;
          }}
          .v2g-date {{
            color: {SLATE_600};
            font-size: 0.88rem;
          }}
          .v2g-source-meta {{
            color: {SLATE_600};
            font-size: 0.9rem;
            margin: 0.2rem 0;
          }}
          .v2g-excerpt {{
            color: {SLATE_600};
            font-size: 0.9rem;
            line-height: 1.45;
            margin: 0.4rem 0 0.25rem 0;
            max-width: 68ch;
            font-style: italic;
          }}
          .v2g-ask-examples {{
            margin: 0.35rem 0 0.85rem 0;
          }}
          .v2g-ask-examples-label {{
            color: {SLATE_600};
            font-size: 0.9rem;
            margin-bottom: 0.45rem;
          }}
          .v2g-hairline {{
            border: none;
            border-top: 1px solid rgba(148,163,184,0.4);
            margin: 1rem 0 1.25rem 0;
          }}
          .v2g-cta-hint {{
            color: {SLATE_600};
            font-size: 0.95rem;
            max-width: 52ch;
            margin: 0.5rem 0 0.25rem 0;
          }}
          /* Keep chat readable; soft bubble contrast without purple glow */
          div[data-testid="stChatMessage"] {{
            background: rgba(255,255,255,0.55);
            border: 1px solid rgba(148,163,184,0.28);
            border-radius: 8px;
            padding: 0.35rem 0.55rem;
            margin-bottom: 0.55rem;
          }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def sidebar_chrome() -> None:
    st.sidebar.markdown("### V2G Intelligence")
    st.sidebar.caption(
        "Knowledge dashboard for vehicle-to-grid standards and source documents."
    )
    st.sidebar.caption(f"Corpus file: {default_db_path().name}")
    st.sidebar.divider()
    st.sidebar.markdown(
        "Ask grounded questions against this corpus. "
        "Browse Dashboard, Sources, and Documents for evidence."
    )


def _brand_eyebrow() -> None:
    """Teal brand line above page titles (st.html avoids markdown HTML stripping)."""
    st.html('<div class="v2g-brand">V2G Intelligence Platform</div>')


def require_db() -> None:
    """Stop the page with a clear error if the mock DB is missing."""
    if db_exists():
        return
    path = default_db_path()
    _brand_eyebrow()
    st.title("Database not found")
    st.error("Schema corpus SQLite file is missing")
    st.markdown(
        f"""
The database was not found at:

`{path}`

**Fix:** place `src/database/data/v2g.sqlite3` in the repo, or set
`DATABASE_PATH` to an absolute path. No secrets are required for local browse.
        """
    )
    st.stop()


def render_db_error(exc: Exception) -> None:
    _brand_eyebrow()
    st.title("Could not read the database")
    st.error(str(exc))
    st.exception(exc)
    st.caption(f"Resolved path: `{default_db_path()}`")
    st.stop()


def page_header(title: str, subtitle: str) -> None:
    _brand_eyebrow()
    st.title(title)
    st.html(f'<p class="v2g-muted">{subtitle}</p>')


def bootstrap(page_title: str) -> None:
    """Page config + CSS + sidebar + DB gate. Call once at top of each page."""
    apply_page_config(page_title)
    inject_css()
    sidebar_chrome()
    require_db()
