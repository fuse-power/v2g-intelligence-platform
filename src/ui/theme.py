"""Shared Fuse teal/slate chrome for the V2G Streamlit UI.

Step 2 design tokens (approved Step 1). Colours / type / charts are named
constants. CSS covers only what Streamlit 1.4x config.toml cannot (hero,
cites, chips, chat, ask-example scoping). No db/RAG logic changes.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Optional

import streamlit as st

try:
    from db import db_exists, default_db_path
except Exception:  # noqa: BLE001
    def db_exists() -> bool:  # type: ignore[misc]
        return True

    def default_db_path() -> Path:  # type: ignore[misc]
        return Path("src") / "database" / "data" / "v2g.sqlite3"

# ---------------------------------------------------------------------------
# Colour tokens (Step 1)
# ---------------------------------------------------------------------------
PRIMARY = "#0F766E"
PRIMARY_BRIGHT = "#14B8A6"  # decorative / charts only
PRIMARY_SOFT = "#99F6E4"  # links on dark sidebar
BG = "#F8FAFC"
SURFACE = "#FFFFFF"
SIDEBAR_BG = "#0F172A"
TEXT = "#0F172A"
TEXT_MUTED = "#475569"
TEXT_ON_DARK = "#CBD5E1"
TEXT_ON_PRIMARY = "#FFFFFF"
BORDER = "#CBD5E1"
SUCCESS = "#047857"
WARNING = "#B45309"
ERROR = "#B91C1C"
CITE = PRIMARY
TAG_BG = "rgba(15, 118, 110, 0.12)"
TAG_BORDER = "rgba(15, 118, 110, 0.25)"
DATE_CHIP = TEXT_MUTED
EXPIRED_OPACITY = "0.72"
SURFACE_SUBTLE = "#F1F5F9"

# Backward-compatible aliases
BG_SECONDARY = SURFACE
MUTED = TEXT_MUTED
MUTED_ON_DARK = TEXT_ON_DARK
TEAL = PRIMARY
TEAL_BRIGHT = PRIMARY_BRIGHT
TEAL_SOFT = PRIMARY_SOFT
SLATE_900 = TEXT
SLATE_700 = "#334155"
SLATE_600 = TEXT_MUTED
SLATE_400 = "#94A3B8"  # dark/charts only — not light-bg body text
SLATE_100 = SURFACE_SUBTLE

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
SIZE_HERO = "clamp(1.75rem, 3vw, 2.25rem)"
SIZE_TITLE = "2rem"
SIZE_H2 = "1.5rem"
SIZE_H3 = "1.25rem"
SIZE_BODY = "1rem"
SIZE_ANSWER = "1.0625rem"
SIZE_SOURCE_META = "0.875rem"
SIZE_CHIP = "0.8125rem"
SIZE_CAPTION = "0.875rem"
SIZE_METRIC_VALUE = "1.5rem"
SIZE_METRIC_LABEL = "0.875rem"
SIZE_SIDEBAR = "0.9375rem"
SIZE_SIDEBAR_CAPTION = "0.8125rem"
SIZE_DATAFRAME = "0.875rem"

# Legacy aliases
SIZE_TITLE_HERO = SIZE_HERO
SIZE_TABLE = SIZE_DATAFRAME
SIZE_CITE = SIZE_CHIP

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
# Subtle main-area watermark (does not cover chart hit-targets: pointer-events none)
WATERMARK_OPACITY = 0.09


def logo_path() -> Optional[Path]:
    """Return path to Fuse logo if present; never raise."""
    try:
        for p in _LOGO_CANDIDATES:
            if p.is_file():
                return p
    except OSError:
        return None
    return None


def _logo_data_uri() -> Optional[str]:
    """data: URI for CSS watermark / inline use. None if asset missing."""
    path = logo_path()
    if path is None:
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    mime = "image/png"
    suffix = path.suffix.lower()
    if suffix == ".svg":
        mime = "image/svg+xml"
    elif suffix == ".webp":
        mime = "image/webp"
    elif suffix in {".jpg", ".jpeg"}:
        mime = "image/jpeg"
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _watermark_css() -> str:
    """Fixed corner watermark; empty string when logo asset is absent."""
    uri = _logo_data_uri()
    if not uri:
        return ""
    return f"""
          /* Fuse logo watermark — faint, non-interactive, bottom-right of app */
          div[data-testid="stAppViewContainer"]::after {{
            content: "";
            position: fixed;
            right: 1.5rem;
            bottom: 1.1rem;
            width: min(220px, 26vw);
            height: min(115px, 14vw);
            background: url("{uri}") center / contain no-repeat;
            opacity: {WATERMARK_OPACITY};
            pointer-events: none;
            z-index: 40;
          }}
          @media (max-width: 720px) {{
            div[data-testid="stAppViewContainer"]::after {{
              width: min(140px, 38vw);
              height: min(72px, 20vw);
              opacity: {max(0.06, WATERMARK_OPACITY - 0.02)};
              right: 0.75rem;
              bottom: 0.75rem;
            }}
          }}
    """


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


def apply_plotly_theme(fig: Any, *, height: Optional[int] = None) -> Any:
    """Apply the shared Plotly layout from design tokens. Returns fig."""
    fig.update_layout(
        showlegend=getattr(fig.layout, "showlegend", None),
        margin=dict(l=12, r=12, t=52, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT_BODY, color=SLATE_700, size=12),
        title_font=dict(family=FONT_DISPLAY, size=16, color=TEXT),
        hoverlabel=dict(
            bgcolor=TEXT,
            font_size=12,
            font_family=FONT_BODY,
            font_color=SURFACE,
        ),
        height=height,
        colorway=list(CHART_COLORS),
    )
    return fig


def inject_css() -> None:
    """CSS beyond Streamlit 1.4x config: hero, cites/chips, chat, scoped ask examples."""
    watermark = _watermark_css()
    st.markdown(
        f"""
        <style>
          /* Backup webfonts if config URL faces fail to load */
          @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500;700&family=Libre+Franklin:wght@400;500;600;700&family=Source+Serif+4:opsz,wght@8..60,500;8..60,600;8..60,700&display=swap');

          {watermark}

          :root {{
            --v2g-primary: {PRIMARY};
            --v2g-primary-bright: {PRIMARY_BRIGHT};
            --v2g-primary-soft: {PRIMARY_SOFT};
            --v2g-bg: {BG};
            --v2g-surface: {SURFACE};
            --v2g-sidebar-bg: {SIDEBAR_BG};
            --v2g-text: {TEXT};
            --v2g-text-muted: {TEXT_MUTED};
            --v2g-text-on-dark: {TEXT_ON_DARK};
            --v2g-text-on-primary: {TEXT_ON_PRIMARY};
            --v2g-border: {BORDER};
            --v2g-success: {SUCCESS};
            --v2g-warning: {WARNING};
            --v2g-error: {ERROR};
            --v2g-cite: {CITE};
            --v2g-tag-bg: {TAG_BG};
            --v2g-tag-border: {TAG_BORDER};
            --v2g-surface-subtle: {SURFACE_SUBTLE};
            --v2g-font-display: {FONT_DISPLAY};
            --v2g-font-body: {FONT_BODY};
            --v2g-font-mono: {FONT_MONO};
            --v2g-size-hero: {SIZE_HERO};
            --v2g-size-answer: {SIZE_ANSWER};
            --v2g-size-source-meta: {SIZE_SOURCE_META};
            --v2g-size-chip: {SIZE_CHIP};
            --v2g-size-caption: {SIZE_CAPTION};
            --v2g-size-metric-value: {SIZE_METRIC_VALUE};
            --v2g-size-metric-label: {SIZE_METRIC_LABEL};
            --v2g-size-dataframe: {SIZE_DATAFRAME};
            --v2g-expired-opacity: {EXPIRED_OPACITY};
          }}

          .block-container {{
            padding-top: 1.1rem;
            padding-bottom: 2.5rem;
            max-width: 1280px;
          }}

          /* Metric cards — config lacks metricValueFontSize on 1.49 */
          div[data-testid="stMetric"] {{
            background: var(--v2g-surface);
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
            color: var(--v2g-text-muted);
            font-family: var(--v2g-font-body);
          }}

          [data-testid="stDataFrame"],
          [data-testid="stTable"] {{
            font-size: var(--v2g-size-dataframe);
          }}

          /* Sidebar: colours mostly from [theme.sidebar]; no * !important hammer */
          section[data-testid="stSidebar"] div.stButton > button {{
            border-radius: 8px !important;
            border: 1px solid var(--v2g-border) !important;
            background: var(--v2g-surface) !important;
            color: var(--v2g-text) !important;
            text-align: left !important;
            justify-content: flex-start !important;
            font-family: var(--v2g-font-body) !important;
          }}
          section[data-testid="stSidebar"] div.stButton > button:hover {{
            border-color: var(--v2g-primary) !important;
            background: var(--v2g-surface-subtle) !important;
          }}

          .v2g-logo-fallback {{
            font-family: var(--v2g-font-display);
            font-size: 1.25rem;
            font-weight: 650;
            color: {BG} !important;
            letter-spacing: 0.02em;
            margin: 0.35rem 0 0.15rem;
          }}
          .v2g-logo-fallback-inline {{
            font-family: var(--v2g-font-display);
            font-weight: 650;
            color: var(--v2g-primary-soft);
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
            font-size: var(--v2g-size-hero);
            font-weight: 650;
            letter-spacing: -0.02em;
            color: {BG};
            line-height: 1.15;
            margin: 0;
          }}
          .v2g-hero-sub {{
            font-family: var(--v2g-font-body);
            font-size: {SIZE_BODY};
            color: var(--v2g-text-on-dark);
            max-width: 46ch;
            margin: 0.35rem 0 0;
            line-height: 1.5;
          }}
          .v2g-hero-caption {{
            font-family: var(--v2g-font-body);
            font-size: var(--v2g-size-caption);
            color: var(--v2g-text-on-dark);
            margin: 0.85rem 0 0;
          }}

          .v2g-muted {{
            color: var(--v2g-text-muted);
            font-size: {SIZE_BODY};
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
            color: var(--v2g-text-muted);
            font-size: var(--v2g-size-caption);
          }}
          .v2g-banner {{
            border-left: 3px solid var(--v2g-primary);
            background: rgba(15, 118, 110, 0.08);
            padding: 0.7rem 0.95rem;
            border-radius: 0 8px 8px 0;
            color: var(--v2g-text-muted);
            font-size: {SIZE_BODY};
            margin: 0 0 1rem 0;
          }}
          .v2g-tag {{
            display: inline-block;
            background: var(--v2g-tag-bg);
            color: var(--v2g-primary);
            border: 1px solid var(--v2g-tag-border);
            border-radius: 4px;
            padding: 0.15rem 0.45rem;
            margin: 0.15rem 0.25rem 0.15rem 0;
            font-size: var(--v2g-size-chip);
            font-family: var(--v2g-font-mono);
          }}
          .v2g-answer {{
            max-width: 72ch;
            color: var(--v2g-text);
            font-size: var(--v2g-size-answer);
            line-height: 1.6;
            margin: 0.35rem 0 0.85rem 0;
            font-family: var(--v2g-font-body);
          }}
          .v2g-answer p {{
            margin: 0 0 0.65rem 0;
          }}

          .v2g-source-row {{
            background: var(--v2g-surface);
            border: 1px solid var(--v2g-border);
            border-radius: 8px;
            padding: 0.7rem 0.85rem;
            margin: 0.45rem 0;
          }}
          .v2g-source-row.v2g-expired {{
            opacity: var(--v2g-expired-opacity);
            border-left: 3px solid {WARNING};
          }}
          .v2g-cite {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 1.6rem;
            height: 1.6rem;
            margin-right: 0.45rem;
            border-radius: 4px;
            background: var(--v2g-cite);
            color: var(--v2g-text-on-primary);
            font-family: var(--v2g-font-mono);
            font-weight: 700;
            font-size: var(--v2g-size-chip);
          }}
          .v2g-date {{
            color: {DATE_CHIP};
            font-size: var(--v2g-size-source-meta);
            margin: 0.2rem 0;
          }}
          .v2g-source-meta {{
            color: var(--v2g-text-muted);
            font-size: var(--v2g-size-source-meta);
            margin: 0.2rem 0;
          }}
          .v2g-excerpt {{
            color: var(--v2g-text-muted);
            font-size: var(--v2g-size-source-meta);
            line-height: 1.45;
            margin: 0.35rem 0 0.15rem 0;
            max-width: 68ch;
            font-style: italic;
          }}
          .v2g-ask-examples {{
            background: var(--v2g-surface);
            border: 1px dashed var(--v2g-border);
            border-radius: 8px;
            padding: 1rem 1.1rem;
            margin-bottom: 0.85rem;
          }}
          .v2g-ask-examples-label {{
            color: var(--v2g-text-muted);
            font-size: var(--v2g-size-caption);
            font-weight: 600;
            margin-bottom: 0.35rem;
            font-family: var(--v2g-font-body);
          }}
          /* Scoped example Q buttons (Ask keys ask_ex_*) — not all secondary buttons */
          [class*="st-key-ask_ex_"] button {{
            text-align: left !important;
            justify-content: flex-start !important;
            border: 1px solid var(--v2g-border) !important;
            background: var(--v2g-surface) !important;
            color: var(--v2g-text) !important;
            border-radius: 6px !important;
            font-weight: 500 !important;
            font-family: var(--v2g-font-body) !important;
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
            background: var(--v2g-surface) !important;
            border: 1px solid var(--v2g-border) !important;
            border-radius: 8px !important;
            padding: 0.85rem 1rem !important;
            margin: 0.55rem 0 !important;
          }}
          [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
            background: var(--v2g-surface-subtle) !important;
            border-color: var(--v2g-border) !important;
          }}
          [data-testid="stChatMessage"] p {{
            font-size: {SIZE_BODY} !important;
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
            background: var(--v2g-surface) !important;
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
`DATABASE_PATH`, or configure Azure SQL connection env vars.
No passwords are stored in this kit.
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
