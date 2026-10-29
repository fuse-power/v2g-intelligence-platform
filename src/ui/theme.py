"""Shared Fuse teal/slate chrome for the V2G Streamlit UI.

Design system: cool electric grid look. Colours / type / charts are named
constants; CSS covers what Streamlit 1.39 config.toml cannot (webfonts,
dark sidebar, hero, chat, cites). Does not touch connection.py / db.py logic.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import streamlit as st

# Prefer Frank's live helpers; fall back gracefully if names differ.
try:
    from db import db_exists, default_db_path
except Exception:  # noqa: BLE001
    def db_exists() -> bool:  # type: ignore[misc]
        return True

    def default_db_path() -> Path:  # type: ignore[misc]
        return Path("src") / "database" / "data" / "v2g.sqlite3"

# ---------------------------------------------------------------------------
# Palette (approved design system)
# ---------------------------------------------------------------------------
PRIMARY = "#0F766E"
PRIMARY_BRIGHT = "#14B8A6"  # decorative / charts only — not small text on light
BG = "#F8FAFC"
BG_SECONDARY = "#FFFFFF"
SIDEBAR_BG = "#0F172A"
TEXT = "#0F172A"
MUTED = "#475569"  # AA on light (~7.24:1); do not use SLATE_400 on light text
MUTED_ON_DARK = "#CBD5E1"
BORDER = "#CBD5E1"
SUCCESS = "#047857"
WARNING = "#B45309"
ERROR = "#B91C1C"

# Backward-compatible aliases used by Dashboard / older imports
TEAL = PRIMARY
TEAL_BRIGHT = PRIMARY_BRIGHT
TEAL_SOFT = "#99F6E4"  # links on dark sidebar only
SLATE_900 = TEXT
SLATE_700 = "#334155"
SLATE_600 = MUTED
SLATE_400 = "#94A3B8"  # dark surfaces / charts only — not light-bg body text
SLATE_100 = "#F1F5F9"

CHART_COLORS = [
    "#0F766E",
    "#0EA5A4",
    "#0369A1",
    "#334155",
    "#D97706",
    "#78716C",
    "#14B8A6",
    "#64748B",
]

# ---------------------------------------------------------------------------
# Type scale (rem) + font stacks
# ---------------------------------------------------------------------------
SIZE_TITLE = "2rem"
SIZE_TITLE_HERO = "clamp(1.75rem, 3vw, 2.25rem)"
SIZE_H2 = "1.5rem"
SIZE_H3 = "1.25rem"
SIZE_BODY = "1rem"
SIZE_CAPTION = "0.875rem"
SIZE_METRIC_VALUE = "1.5rem"
SIZE_METRIC_LABEL = "0.875rem"
SIZE_SIDEBAR = "0.9375rem"
SIZE_SIDEBAR_CAPTION = "0.8125rem"
SIZE_TABLE = "0.875rem"
SIZE_CITE = "0.8125rem"

FONT_DISPLAY = '"Source Serif 4", "Iowan Old Style", Georgia, serif'
FONT_BODY = '"Libre Franklin", "Segoe UI", system-ui, sans-serif'
FONT_MONO = '"IBM Plex Mono", ui-monospace, Menlo, Consolas, monospace'

_UI_DIR = Path(__file__).resolve().parent
_ASSETS_DIR = _UI_DIR / "assets"
_LOGO_CANDIDATES = (
    _ASSETS_DIR / "fuse-logo.png",
    _ASSETS_DIR / "fuse-logo.svg",
    _ASSETS_DIR / "fuse-logo.webp",
)


def logo_path() -> Optional[Path]:
    """Return path to Fuse logo if present; never raise."""
    try:
        for p in _LOGO_CANDIDATES:
            if p.is_file():
                return p
    except OSError:
        return None
    return None


def render_logo(
    *,
    width: int = 120,
    location: str = "sidebar",
    fallback_text: str = "Fuse Power",
) -> bool:
    """Render logo image if file exists; else text fallback. Returns True if image shown."""
    path = logo_path()
    if path is not None:
        try:
            if location == "sidebar":
                st.sidebar.image(str(path), width=width)
            else:
                st.image(str(path), width=width)
            return True
        except Exception:  # noqa: BLE001
            pass
    if location == "sidebar":
        st.sidebar.markdown(
            f'<div class="v2g-logo-fallback">{fallback_text}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<span class="v2g-logo-fallback-inline">{fallback_text}</span>',
            unsafe_allow_html=True,
        )
    return False


def backend_caption() -> str:
    """User-facing corpus label (no infra details)."""
    return "Connected corpus"


def apply_page_config(page_title: str = "V2G Intelligence") -> None:
    st.set_page_config(
        page_title=page_title,
        page_icon=None,
        layout="wide",
        initial_sidebar_state="expanded",
    )


def inject_css() -> None:
    """CSS beyond Streamlit 1.39 config.toml (webfonts, sidebar, hero, chat, cites)."""
    st.markdown(
        f"""
        <style>
          @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500;700&family=Libre+Franklin:wght@400;500;600;700&family=Source+Serif+4:opsz,wght@8..60,500;8..60,600;8..60,700&display=swap');

          :root {{
            --v2g-primary: {PRIMARY};
            --v2g-primary-bright: {PRIMARY_BRIGHT};
            --v2g-bg: {BG};
            --v2g-bg-secondary: {BG_SECONDARY};
            --v2g-sidebar-bg: {SIDEBAR_BG};
            --v2g-text: {TEXT};
            --v2g-muted: {MUTED};
            --v2g-muted-on-dark: {MUTED_ON_DARK};
            --v2g-border: {BORDER};
            --v2g-success: {SUCCESS};
            --v2g-warning: {WARNING};
            --v2g-error: {ERROR};
            --v2g-teal-soft: {TEAL_SOFT};
            --v2g-font-display: {FONT_DISPLAY};
            --v2g-font-body: {FONT_BODY};
            --v2g-font-mono: {FONT_MONO};
            --v2g-size-title: {SIZE_TITLE};
            --v2g-size-title-hero: {SIZE_TITLE_HERO};
            --v2g-size-h2: {SIZE_H2};
            --v2g-size-h3: {SIZE_H3};
            --v2g-size-body: {SIZE_BODY};
            --v2g-size-caption: {SIZE_CAPTION};
            --v2g-size-metric-value: {SIZE_METRIC_VALUE};
            --v2g-size-metric-label: {SIZE_METRIC_LABEL};
            --v2g-size-sidebar: {SIZE_SIDEBAR};
            --v2g-size-sidebar-caption: {SIZE_SIDEBAR_CAPTION};
            --v2g-size-table: {SIZE_TABLE};
            --v2g-size-cite: {SIZE_CITE};
          }}

          html, body, [data-testid="stAppViewContainer"] {{
            font-family: var(--v2g-font-body);
            font-size: var(--v2g-size-body);
            color: var(--v2g-text);
          }}

          .stApp {{
            background: var(--v2g-bg);
          }}

          .block-container {{
            padding-top: 1.1rem;
            padding-bottom: 2.5rem;
            max-width: 1280px;
          }}

          h1 {{
            color: var(--v2g-text);
            font-family: var(--v2g-font-display);
            font-size: var(--v2g-size-title);
            font-weight: 650;
            letter-spacing: -0.02em;
          }}
          h2 {{
            color: var(--v2g-text);
            font-family: var(--v2g-font-display);
            font-size: var(--v2g-size-h2);
            font-weight: 650;
            letter-spacing: -0.02em;
          }}
          h3 {{
            color: var(--v2g-text);
            font-family: var(--v2g-font-display);
            font-size: var(--v2g-size-h3);
            font-weight: 650;
            letter-spacing: -0.02em;
          }}

          [data-testid="stCaption"] {{
            font-size: var(--v2g-size-caption) !important;
            color: var(--v2g-muted) !important;
            font-family: var(--v2g-font-body);
          }}

          [data-testid="stDataFrame"],
          [data-testid="stTable"] {{
            font-size: var(--v2g-size-table);
            font-family: var(--v2g-font-body);
          }}

          div[data-testid="stMetric"] {{
            background: var(--v2g-bg-secondary);
            border: 1px solid var(--v2g-border);
            border-radius: 10px;
            padding: 0.65rem 0.85rem 0.75rem;
          }}
          div[data-testid="stMetricValue"] {{
            font-size: var(--v2g-size-metric-value);
            color: var(--v2g-text);
            font-family: var(--v2g-font-mono);
            font-weight: 700;
          }}
          div[data-testid="stMetricLabel"] {{
            font-size: var(--v2g-size-metric-label);
            color: var(--v2g-muted);
            font-family: var(--v2g-font-body);
          }}

          /* Dark sidebar — config.toml secondaryBackgroundColor stays white for widgets */
          section[data-testid="stSidebar"] {{
            background: var(--v2g-sidebar-bg);
            border-right: 1px solid rgba(203, 213, 225, 0.18);
          }}
          section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
          section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] li,
          section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] span {{
            color: var(--v2g-muted-on-dark) !important;
            font-size: var(--v2g-size-sidebar);
            font-family: var(--v2g-font-body);
          }}
          section[data-testid="stSidebar"] h1,
          section[data-testid="stSidebar"] h2,
          section[data-testid="stSidebar"] h3 {{
            color: {BG} !important;
            font-family: var(--v2g-font-display);
          }}
          section[data-testid="stSidebar"] a {{
            color: var(--v2g-teal-soft) !important;
          }}
          section[data-testid="stSidebar"] [data-testid="stCaption"] {{
            color: var(--v2g-muted-on-dark) !important;
            font-size: var(--v2g-size-sidebar-caption) !important;
          }}
          section[data-testid="stSidebar"] div.stButton > button {{
            border-radius: 8px !important;
            border: 1px solid var(--v2g-border) !important;
            background: var(--v2g-bg-secondary) !important;
            color: var(--v2g-text) !important;
            text-align: left !important;
            justify-content: flex-start !important;
            font-family: var(--v2g-font-body) !important;
          }}
          section[data-testid="stSidebar"] div.stButton > button:hover {{
            border-color: var(--v2g-primary) !important;
            background: {SLATE_100} !important;
          }}

          .v2g-logo-fallback {{
            font-family: var(--v2g-font-display);
            font-size: var(--v2g-size-h3);
            font-weight: 650;
            color: {BG} !important;
            letter-spacing: 0.02em;
            margin: 0.35rem 0 0.15rem;
          }}
          .v2g-logo-fallback-inline {{
            font-family: var(--v2g-font-display);
            font-weight: 650;
            color: var(--v2g-teal-soft);
            margin-right: 0.5rem;
          }}

          .v2g-hero {{
            position: relative;
            border-radius: 0;
            margin: 0 -1rem 1.35rem -1rem;
            padding: 1.75rem 1.5rem 1.6rem;
            background: var(--v2g-sidebar-bg);
            color: {BG};
            overflow: hidden;
          }}
          .v2g-hero-inner {{
            position: relative;
            z-index: 1;
            max-width: 52rem;
          }}
          .v2g-hero-brand {{
            font-family: var(--v2g-font-display);
            font-size: var(--v2g-size-title-hero);
            font-weight: 650;
            letter-spacing: -0.02em;
            color: {BG};
            line-height: 1.15;
            margin: 0;
          }}
          .v2g-hero-sub {{
            font-family: var(--v2g-font-body);
            font-size: var(--v2g-size-body);
            color: var(--v2g-muted-on-dark);
            max-width: 46ch;
            margin: 0.35rem 0 0;
            line-height: 1.5;
          }}
          .v2g-hero-caption {{
            font-family: var(--v2g-font-body);
            font-size: var(--v2g-size-caption);
            color: var(--v2g-muted-on-dark);
            margin: 0.85rem 0 0;
          }}

          .v2g-muted {{
            color: var(--v2g-muted);
            font-size: var(--v2g-size-body);
            margin-top: -0.25rem;
            margin-bottom: 1rem;
            max-width: 58ch;
            font-family: var(--v2g-font-body);
          }}
          .v2g-brand {{
            font-size: var(--v2g-size-caption);
            letter-spacing: 0.14em;
            text-transform: uppercase;
            color: var(--v2g-primary);
            font-weight: 700;
            font-family: var(--v2g-font-body);
            margin-bottom: 0.35rem;
          }}
          .v2g-brand + h1 {{
            margin-top: 0.15rem;
          }}
          .v2g-kpi-note {{
            color: var(--v2g-muted);
            font-size: var(--v2g-size-caption);
          }}
          .v2g-banner {{
            border-left: 3px solid var(--v2g-primary);
            background: rgba(15, 118, 110, 0.08);
            padding: 0.7rem 0.95rem;
            border-radius: 0 8px 8px 0;
            color: var(--v2g-muted);
            font-size: var(--v2g-size-body);
            margin: 0 0 1rem 0;
          }}
          .v2g-tag {{
            display: inline-block;
            background: rgba(15, 118, 110, 0.12);
            color: var(--v2g-primary);
            border: 1px solid rgba(15, 118, 110, 0.25);
            border-radius: 4px;
            padding: 0.15rem 0.45rem;
            margin: 0.15rem 0.25rem 0.15rem 0;
            font-size: var(--v2g-size-cite);
            font-family: var(--v2g-font-mono);
          }}
          .v2g-answer {{
            max-width: 72ch;
            color: var(--v2g-text);
            font-size: var(--v2g-size-body);
            line-height: 1.6;
            margin: 0.35rem 0 0.85rem 0;
            font-family: var(--v2g-font-body);
          }}
          .v2g-answer p {{
            margin: 0 0 0.65rem 0;
          }}

          .v2g-source-row {{
            background: var(--v2g-bg-secondary);
            border: 1px solid var(--v2g-border);
            border-radius: 8px;
            padding: 0.7rem 0.85rem;
            margin: 0.45rem 0;
          }}
          .v2g-source-row.v2g-expired {{
            opacity: 0.72;
          }}
          .v2g-cite {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 1.6rem;
            height: 1.6rem;
            margin-right: 0.45rem;
            border-radius: 4px;
            background: var(--v2g-primary);
            color: {BG_SECONDARY};
            font-family: var(--v2g-font-mono);
            font-weight: 700;
            font-size: var(--v2g-size-cite);
          }}
          .v2g-date,
          .v2g-source-meta {{
            color: var(--v2g-muted);
            font-size: var(--v2g-size-caption);
            margin: 0.2rem 0;
          }}
          .v2g-excerpt {{
            color: var(--v2g-muted);
            font-size: var(--v2g-size-caption);
            line-height: 1.45;
            margin: 0.35rem 0 0.15rem 0;
            max-width: 68ch;
            font-style: italic;
          }}
          .v2g-ask-examples {{
            background: var(--v2g-bg-secondary);
            border: 1px dashed var(--v2g-border);
            border-radius: 8px;
            padding: 1rem 1.1rem;
            margin-bottom: 0.85rem;
          }}
          .v2g-ask-examples-label {{
            color: var(--v2g-muted);
            font-size: var(--v2g-size-caption);
            font-weight: 600;
            margin-bottom: 0.35rem;
            font-family: var(--v2g-font-body);
          }}
          .v2g-hairline {{
            border: none;
            border-top: 1px solid var(--v2g-border);
            margin: 1rem 0 1.25rem 0;
          }}
          .v2g-meta-grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 0.35rem 1.25rem;
            margin: 0.5rem 0 1rem;
          }}

          [data-testid="stChatMessage"] {{
            background: var(--v2g-bg-secondary) !important;
            border: 1px solid var(--v2g-border) !important;
            border-radius: 8px !important;
            padding: 0.85rem 1rem !important;
            margin: 0.55rem 0 !important;
          }}
          [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
            background: {SLATE_100} !important;
            border-color: var(--v2g-border) !important;
          }}
          [data-testid="stChatMessage"] p {{
            font-size: var(--v2g-size-body) !important;
            line-height: 1.55 !important;
            color: var(--v2g-text) !important;
            font-family: var(--v2g-font-body);
          }}
          [data-testid="stChatInput"] {{
            border-top: 1px solid var(--v2g-border) !important;
            padding-top: 0.75rem !important;
          }}
          [data-testid="stChatInput"] textarea {{
            border-radius: 8px !important;
            border: 1px solid var(--v2g-border) !important;
            background: var(--v2g-bg-secondary) !important;
            font-family: var(--v2g-font-body) !important;
          }}

          @media (max-width: 768px) {{
            .v2g-hero {{
              margin: 0 0 1rem 0;
              padding: 1.25rem 1rem 1.15rem;
            }}
            .v2g-meta-grid {{
              grid-template-columns: 1fr;
            }}
            div[data-testid="stMetricValue"] {{
              font-size: 1.25rem;
            }}
          }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def sidebar_chrome() -> None:
    """Brand + quiet backend caption. No assignment / mock / Schema chrome."""
    render_logo(width=132, location="sidebar", fallback_text="Fuse Power")
    st.sidebar.markdown("### V2G Intelligence")
    st.sidebar.caption(
        "Knowledge dashboard for vehicle-to-grid standards and source documents."
    )
    st.sidebar.caption("V2G Intelligence")
    st.sidebar.divider()
    st.sidebar.markdown(
        "Ask retrieves from the connected corpus until RAG is wired. "
        "Browse Dashboard, Sources, and Documents for evidence."
    )


def _brand_eyebrow() -> None:
    st.html('<div class="v2g-brand">V2G Intelligence</div>')


def require_db() -> None:
    """Stop the page with a clear error if the corpus is unavailable."""
    try:
        ok = db_exists()
    except Exception:
        ok = True
    if ok:
        return
    path = default_db_path()
    _brand_eyebrow()
    st.title("Database not found")
    st.error("The document corpus is not available")
    st.markdown(
        f"""
The read-only database was not found at:

`{path}`

**Fix:** place the SQLite file at `src/database/data/v2g.sqlite3`, set
`DATABASE_PATH`, or configure Azure SQL (`
connection env vars). No passwords are stored in this kit.
        """
    )
    st.stop()


def render_db_error(exc: Exception) -> None:
    _brand_eyebrow()
    st.title("Could not read the corpus")
    st.error(str(exc))
    with st.expander("Technical details"):
        st.exception(exc)
    try:
        st.caption("")
    except Exception:
        pass
    st.stop()


def page_header(title: str, subtitle: str) -> None:
    _brand_eyebrow()
    st.title(title)
    st.html(f'<p class="v2g-muted">{subtitle}</p>')


def render_dashboard_hero(
    *,
    subtitle: str = (
        "Knowledge dashboard for vehicle-to-grid standards and source documents."
    ),
) -> None:
    """Brand-first hero: Fuse logo + V2G Intelligence, quiet backend caption."""
    from html import escape

    path = logo_path()
    cap = escape(backend_caption())
    sub = escape(subtitle)

    st.markdown('<div class="v2g-hero">', unsafe_allow_html=True)
    logo_col, text_col = st.columns([0.14, 0.86], gap="small")
    with logo_col:
        if path is not None:
            try:
                st.image(str(path), width=64)
            except Exception:  # noqa: BLE001
                st.markdown(
                    '<span class="v2g-logo-fallback-inline">Fuse Power</span>',
                    unsafe_allow_html=True,
                )
        else:
            st.markdown(
                '<span class="v2g-logo-fallback-inline">Fuse Power</span>',
                unsafe_allow_html=True,
            )
    with text_col:
        st.markdown(
            f"""
            <div class="v2g-hero-inner">
              <p class="v2g-hero-brand">V2G Intelligence</p>
              <p class="v2g-hero-sub">{sub}</p>
              <p class="v2g-hero-caption">{cap}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)


def bootstrap(page_title: str) -> None:
    """Page config + CSS + sidebar + DB gate. Call once at top of each page."""
    apply_page_config(page_title)
    inject_css()
    sidebar_chrome()
    require_db()
