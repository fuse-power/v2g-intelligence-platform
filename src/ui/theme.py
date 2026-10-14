"""Shared Fuse-ish teal/slate chrome for the V2G Streamlit UI."""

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
              radial-gradient(1200px 600px at 10% -10%, rgba(20,184,166,0.12), transparent 55%),
              radial-gradient(900px 500px at 100% 0%, rgba(15,23,42,0.06), transparent 50%),
              linear-gradient(180deg, #F8FAFC 0%, #EEF2F6 100%);
          }}
          .block-container {{
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
            max-width: 1280px;
          }}
          h1, h2, h3 {{
            color: {SLATE_900};
            font-weight: 650;
            letter-spacing: -0.025em;
          }}
          div[data-testid="stMetricValue"] {{
            font-size: 1.55rem;
            color: {SLATE_900};
          }}
          div[data-testid="stMetricLabel"] {{
            color: {SLATE_600};
          }}
          section[data-testid="stSidebar"] {{
            background: linear-gradient(180deg, #0F172A 0%, #134E4A 100%);
          }}
          section[data-testid="stSidebar"] * {{
            color: #E2E8F0 !important;
          }}
          section[data-testid="stSidebar"] a {{
            color: #99F6E4 !important;
          }}
          .v2g-muted {{
            color: {SLATE_600};
            font-size: 0.98rem;
            margin-top: -0.35rem;
            margin-bottom: 1rem;
          }}
          .v2g-brand {{
            font-size: 0.78rem;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            color: {TEAL};
            font-weight: 700;
            margin-bottom: 0.15rem;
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
        </style>
        """,
        unsafe_allow_html=True,
    )


def sidebar_chrome() -> None:
    st.sidebar.markdown("### V2G Intelligence")
    st.sidebar.caption("Task 5 · Schema v2 mock · read-only")
    st.sidebar.markdown(f"`{default_db_path().name}`")
    st.sidebar.divider()
    st.sidebar.markdown(
        "RAG retrieval UI connects after Task 4. "
        "This app browses mock SQLite only."
    )


def require_db() -> None:
    """Stop the page with a clear error if the mock DB is missing."""
    if db_exists():
        return
    path = default_db_path()
    st.markdown('<div class="v2g-brand">V2G Intelligence Platform</div>', unsafe_allow_html=True)
    st.title("Database not found")
    st.error("Schema v2 mock SQLite is missing")
    st.markdown(
        f"""
The read-only database was not found at:

`{path}`

**Fix:** copy `src/database/data/v2g.sqlite3` from the Task 1 kit into the
repo, or set `DATABASE_PATH` to an absolute path. No secrets are required
for local browse.
        """
    )
    st.stop()


def render_db_error(exc: Exception) -> None:
    st.markdown('<div class="v2g-brand">V2G Intelligence Platform</div>', unsafe_allow_html=True)
    st.title("Could not read the database")
    st.error(str(exc))
    st.exception(exc)
    st.caption(f"Resolved path: `{default_db_path()}`")
    st.stop()


def page_header(title: str, subtitle: str) -> None:
    st.markdown('<div class="v2g-brand">V2G Intelligence Platform</div>', unsafe_allow_html=True)
    st.title(title)
    st.markdown(f'<p class="v2g-muted">{subtitle}</p>', unsafe_allow_html=True)


def bootstrap(page_title: str) -> None:
    """Page config + CSS + sidebar + DB gate. Call once at top of each page."""
    apply_page_config(page_title)
    inject_css()
    sidebar_chrome()
    require_db()
