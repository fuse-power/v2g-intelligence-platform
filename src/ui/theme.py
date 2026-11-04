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
# Frank Step 4 (b): FUSE blue for hero + primary button. Charts stay teal.
# Contrast (WCAG): white↔#0000FF = 8.59:1 (AA/AAA text). #0000FF on sidebar
# #0F172A = 2.08:1 (fails AA) — sidebar primary/link stay teal / soft teal.
FUSE_BLUE = "#0000FF"
PRIMARY = FUSE_BLUE  # Streamlit primary buttons; tiny accents only (not hero fill)
PRIMARY_BRIGHT = "#3B82F6"  # lighter blue hover/decorative (not charts)
PRIMARY_SOFT = "#99F6E4"  # logo/links on dark sidebar (14.16:1 on #0F172A)
TEAL = "#0F766E"  # charts, cites, watermark, sidebar primary
TEAL_BRIGHT = "#14B8A6"
TEAL_SOFT = PRIMARY_SOFT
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
CITE = TEAL
TAG_BG = "rgba(15, 118, 110, 0.12)"
TAG_BORDER = "rgba(15, 118, 110, 0.25)"
DATE_CHIP = TEXT_MUTED
EXPIRED_OPACITY = "0.72"
SURFACE_SUBTLE = "#F1F5F9"

# Dashboard hero — match sidebar navy (not flat FUSE blue fill)
HERO_BG_START = SIDEBAR_BG  # #0F172A
HERO_BG_END = "#1E293B"  # slate-800, same navy/slate family
HERO_ACCENT = PRIMARY_SOFT  # soft teal corner glow
HERO_TEXT = TEXT_ON_PRIMARY  # #FFFFFF — 17.85:1 on START
HERO_TEXT_MUTED = TEXT_ON_DARK  # #CBD5E1 — 12.02:1 on START

# Backward-compatible aliases
BG_SECONDARY = SURFACE
MUTED = TEXT_MUTED
MUTED_ON_DARK = TEXT_ON_DARK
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

# Professional web fonts (Google Fonts CDN). Source Sans 3 pairs with Source Serif 4
# for Fuse navy branding; IBM Plex Mono for cites/code. Avoid Inter/Roboto/Arial hero stacks.
FONT_DISPLAY = '"Source Serif 4", "Iowan Old Style", Georgia, serif'
FONT_BODY = '"Source Sans 3", "Segoe UI", sans-serif'
FONT_MONO = '"IBM Plex Mono", "Cascadia Mono", Menlo, Consolas, monospace'

_UI_DIR = Path(__file__).resolve().parent
_ASSETS_DIR = _UI_DIR / "assets"
_LOGO_ALPHA = _ASSETS_DIR / "fuse_logo_alpha.png"
_LOGO_RAW = _ASSETS_DIR / "fuse_logo.png"
_LOGO_ICON = _ASSETS_DIR / "fuse_logo_icon.png"
_LOGO_LEGACY = (
    _ASSETS_DIR / "fuse-logo.png",
    _ASSETS_DIR / "fuse-logo.svg",
    _ASSETS_DIR / "fuse-logo.webp",
)
_WATERMARK_POSITIONS = {
    "center": "center center",
    "bottom right": "right 1.5rem bottom 1.25rem",
    "top right": "right 1.5rem top 1.25rem",
}


def logo_path() -> Optional[Path]:
    """Prefer alpha mask asset; fall back to raw / legacy filenames."""
    try:
        for p in (_LOGO_ALPHA, _LOGO_RAW, *_LOGO_LEGACY):
            if p.is_file():
                return p
    except OSError:
        return None
    return None


def icon_path() -> Optional[Path]:
    try:
        if _LOGO_ICON.is_file():
            return _LOGO_ICON
    except OSError:
        return None
    return logo_path()


@st.cache_data(show_spinner=False)
def _logo_data_uri(filename: str = "fuse_logo_alpha.png") -> Optional[str]:
    """Cached base64 data URI for CSS mask / inline use."""
    path = _ASSETS_DIR / filename
    if not path.is_file():
        # Fallbacks
        for cand in (_LOGO_ALPHA, _LOGO_RAW, *_LOGO_LEGACY):
            if cand.is_file():
                path = cand
                break
        else:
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
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _tinted_logo_png(color: str = PRIMARY_SOFT, size: Optional[int] = None) -> Optional[bytes]:
    """Rasterize alpha mask filled with ``color`` (never raw FUSE blue on dark UI)."""
    path = _LOGO_ALPHA if _LOGO_ALPHA.is_file() else logo_path()
    if path is None:
        return None
    try:
        from PIL import Image
        import numpy as np
    except Exception:  # noqa: BLE001
        return None
    try:
        img = Image.open(path).convert("RGBA")
        if size:
            img.thumbnail((size, size), Image.Resampling.LANCZOS)
        arr = np.asarray(img).copy()
        hex_c = color.lstrip("#")
        if len(hex_c) != 6:
            return None
        r, g, b = int(hex_c[0:2], 16), int(hex_c[2:4], 16), int(hex_c[4:6], 16)
        alpha = arr[:, :, 3]
        arr[:, :, 0] = r
        arr[:, :, 1] = g
        arr[:, :, 2] = b
        arr[:, :, 3] = alpha
        from io import BytesIO

        buf = BytesIO()
        Image.fromarray(arr, "RGBA").save(buf, format="PNG", optimize=True)
        return buf.getvalue()
    except Exception:  # noqa: BLE001
        return None


def watermark(
    enabled: bool = True,
    color: str = TEAL,
    opacity: float = 0.06,
    size: str = "min(42vw, 520px)",
    position: str = "center",
    rotate: float = 0,
    tile: bool = False,
) -> None:
    """Inject a masked Fuse watermark under main content (pointer-events: none).

    Uses ``mask-image`` so the mark is tinted with ``color`` (default teal),
    never the source #0000FF ink. Positions: center | bottom right | top right.
    """
    if not enabled:
        # Clear any prior watermark rules from a previous page in the session.
        st.markdown(
            """
            <style>
              div[data-testid="stAppViewContainer"]::before {
                content: none !important;
                display: none !important;
              }
            </style>
            """,
            unsafe_allow_html=True,
        )
        return

    uri = _logo_data_uri("fuse_logo_alpha.png")
    if not uri:
        return

    pos_key = (position or "center").strip().lower()
    mask_pos = _WATERMARK_POSITIONS.get(pos_key, _WATERMARK_POSITIONS["center"])
    if tile:
        opacity = 0.035
        size = "180px"
        rotate = -18.0 if rotate == 0 else rotate
        repeat = "repeat"
        mask_pos = "center"
    else:
        repeat = "no-repeat"

    rotate_rule = f"transform: rotate({rotate}deg);" if rotate else ""
    # Large fixed layer; mask places the glyph. Under content, never intercepts clicks.
    st.markdown(
        f"""
        <style>
          div[data-testid="stAppViewContainer"]::before {{
            content: "";
            position: fixed;
            inset: 0;
            pointer-events: none;
            z-index: 0;
            background-color: {color};
            opacity: {opacity};
            -webkit-mask-image: url("{uri}");
            mask-image: url("{uri}");
            -webkit-mask-size: {size};
            mask-size: {size};
            -webkit-mask-repeat: {repeat};
            mask-repeat: {repeat};
            -webkit-mask-position: {mask_pos};
            mask-position: {mask_pos};
            {rotate_rule}
          }}
          /* Keep page content above the watermark layer */
          section.main, [data-testid="stSidebar"] {{
            position: relative;
            z-index: 1;
          }}
          @media (max-width: 420px) {{
            div[data-testid="stAppViewContainer"]::before {{
              -webkit-mask-size: min(70vw, 280px);
              mask-size: min(70vw, 280px);
              opacity: {max(0.04, opacity - 0.01)};
            }}
          }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_logo(
    *,
    width: int = 120,
    location: str = "sidebar",
    fallback_text: str = "Fuse Power",
) -> bool:
    """Render tinted logo if asset exists; else text fallback. Returns True if image shown."""
    tinted = _tinted_logo_png(PRIMARY_SOFT if location == "sidebar" else PRIMARY_SOFT, size=width * 2)
    if tinted is not None:
        try:
            from io import BytesIO

            bio = BytesIO(tinted)
            if location == "sidebar":
                st.sidebar.image(bio, width=width)
            else:
                st.image(bio, width=width)
            return True
        except Exception:  # noqa: BLE001
            pass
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
    """User-facing hero caption (no infra details)."""
    return "Explore · Compare · Ask with sources"


def apply_page_config(page_title: str = "V2G Intelligence") -> None:
    icon = icon_path()
    st.set_page_config(
        page_title=page_title,
        page_icon=str(icon) if icon is not None else None,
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
    st.markdown(
        f"""
        <style>
          /* Webfonts from Google Fonts CDN (Ask chat + app chrome) */
          @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;700&family=Source+Sans+3:wght@400;500;600;700&family=Source+Serif+4:opsz,wght@8..60,500;8..60,600;8..60,700&display=swap');

          /* Quiet page wash — watermark sits above this, under content */
          .stApp {{
            background: linear-gradient(165deg, {BG} 0%, {SURFACE_SUBTLE} 55%, #E8EEF4 100%);
          }}

          :root {{
            --v2g-primary: {PRIMARY};
            --v2g-fuse-blue: {FUSE_BLUE};
            --v2g-teal: {TEAL};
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
            --v2g-size-sidebar: {SIZE_SIDEBAR};
            --v2g-size-sidebar-caption: {SIZE_SIDEBAR_CAPTION};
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

          /* —— Sidebar chrome: Source Sans 3 for nav/labels; serif brand only —— */
          section[data-testid="stSidebar"] {{
            font-family: var(--v2g-font-body) !important;
          }}
          /* Brand serif — beat .stMarkdown p specificity */
          section[data-testid="stSidebar"] .stMarkdown p.v2g-sidebar-brand,
          section[data-testid="stSidebar"] p.v2g-sidebar-brand {{
            font-family: var(--v2g-font-display) !important;
            font-size: 1.05rem !important;
            font-weight: 650 !important;
            color: {BG} !important;
            letter-spacing: -0.01em;
            margin: 0.15rem 0 0.55rem 0 !important;
            line-height: 1.25 !important;
          }}
          /* Multipage nav — force body sans (config headingFont otherwise leaks serif) */
          section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a,
          section[data-testid="stSidebar"] [data-testid="stSidebarNav"] span,
          section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"],
          section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] span {{
            font-family: var(--v2g-font-body) !important;
            font-size: var(--v2g-size-sidebar) !important;
            font-weight: 500 !important;
          }}
          section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] {{
            border-radius: 8px !important;
            transition: background 0.12s ease, color 0.12s ease;
          }}
          section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover {{
            background: rgba(153, 246, 228, 0.12) !important;
          }}
          section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-selected="true"],
          section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] {{
            background: rgba(153, 246, 228, 0.18) !important;
            font-weight: 650 !important;
          }}
          section[data-testid="stSidebar"] label,
          section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
          section[data-testid="stSidebar"] .stMarkdown p:not(.v2g-sidebar-brand),
          section[data-testid="stSidebar"] .stMarkdown {{
            font-family: var(--v2g-font-body) !important;
            color: var(--v2g-text-on-dark) !important;
          }}
          section[data-testid="stSidebar"] label,
          section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] {{
            font-size: var(--v2g-size-sidebar-caption) !important;
            font-weight: 600 !important;
          }}
          section[data-testid="stSidebar"] div.stButton > button {{
            border-radius: 8px !important;
            border: 1px solid #334155 !important;
            background: rgba(248, 250, 252, 0.96) !important;
            color: var(--v2g-text) !important;
            text-align: left !important;
            justify-content: flex-start !important;
            font-family: var(--v2g-font-body) !important;
            font-size: var(--v2g-size-sidebar) !important;
          }}
          section[data-testid="stSidebar"] div.stButton > button:hover {{
            border-color: var(--v2g-primary-soft) !important;
            background: #FFFFFF !important;
          }}
          section[data-testid="stSidebar"] [data-testid="stExpander"] {{
            border: 1px solid #334155 !important;
            border-radius: 8px !important;
            background: rgba(15, 23, 42, 0.45) !important;
          }}
          section[data-testid="stSidebar"] [data-testid="stExpander"] summary {{
            font-family: var(--v2g-font-body) !important;
            font-size: var(--v2g-size-sidebar) !important;
            font-weight: 600 !important;
            color: {BG} !important;
          }}
          section[data-testid="stSidebar"] [data-testid="stExpander"] summary [data-testid="stMarkdownContainer"],
          section[data-testid="stSidebar"] [data-testid="stExpander"] summary [data-testid="stMarkdownContainer"] p {{
            font-family: var(--v2g-font-body) !important;
            font-weight: 600 !important;
            color: {BG} !important;
          }}
          /* Material Symbols often fail → raw "keyboard_arrow_down". Hide + CSS chevron. */
          section[data-testid="stSidebar"] [data-testid="stExpander"] summary [data-testid="stIconMaterial"] {{
            font-size: 0 !important;
            width: 1rem !important;
            min-width: 1rem !important;
            height: 1rem !important;
            line-height: 1 !important;
            overflow: hidden !important;
            color: transparent !important;
            position: relative !important;
            display: inline-block !important;
            vertical-align: middle !important;
            margin-right: 0.35rem !important;
          }}
          section[data-testid="stSidebar"] [data-testid="stExpander"] summary [data-testid="stIconMaterial"]::before {{
            content: "▸";
            font-size: 0.85rem !important;
            font-family: var(--v2g-font-body) !important;
            font-weight: 700 !important;
            color: {BG} !important;
            position: absolute;
            left: 0;
            top: 50%;
            transform: translateY(-50%);
            speak: never;
          }}
          section[data-testid="stSidebar"] [data-testid="stExpander"] details[open] > summary [data-testid="stIconMaterial"]::before {{
            content: "▾";
          }}
          /* White select controls on dark sidebar — dark option text (WCAG) */
          section[data-testid="stSidebar"] [data-baseweb="select"] > div,
          section[data-testid="stSidebar"] [data-baseweb="select"] span,
          section[data-testid="stSidebar"] [data-baseweb="select"] input {{
            color: {TEXT} !important;
          }}
          /* BaseWeb menus portal to body — force dark text on white list */
          div[data-baseweb="popover"] li[role="option"],
          div[data-baseweb="popover"] ul[role="listbox"] li,
          div[data-baseweb="popover"] [role="option"] span,
          ul[data-testid="stSelectboxVirtualDropdown"] li,
          ul[data-testid="stSelectboxVirtualDropdown"] li span {{
            color: {TEXT} !important;
          }}
          div[data-baseweb="popover"] li[role="option"][aria-selected="true"],
          ul[data-testid="stSelectboxVirtualDropdown"] li[aria-selected="true"] {{
            color: {TEXT} !important;
            font-weight: 600 !important;
          }}

          /* Ask history — body sans section title */
          section[data-testid="stSidebar"] .v2g-ask-history h3 {{
            font-family: var(--v2g-font-body) !important;
            font-size: 0.95rem !important;
            font-weight: 650 !important;
            color: {BG} !important;
            margin: 0.25rem 0 0.4rem 0 !important;
            letter-spacing: 0.01em;
          }}
          section[data-testid="stSidebar"] [class*="st-key-chat_"] button,
          section[data-testid="stSidebar"] [class*="st-key-ask_del_"] button,
          section[data-testid="stSidebar"] [class*="st-key-ask_new_chat"] button {{
            font-family: var(--v2g-font-body) !important;
            font-size: var(--v2g-size-sidebar) !important;
            font-variant-numeric: normal !important;
          }}
          section[data-testid="stSidebar"] [class*="st-key-ask_del_"] button {{
            justify-content: center !important;
            text-align: center !important;
            padding-left: 0.35rem !important;
            padding-right: 0.35rem !important;
            min-height: 2.25rem !important;
          }}
          /* Ask history ✕: hidden until row hover / keyboard focus (fine pointers) */
          @media (hover: hover) and (pointer: fine) {{
            section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-ask_del_"]) [class*="st-key-ask_del_"]:not([class*="st-key-ask_del_confirm_"]) {{
              opacity: 0;
              pointer-events: none;
              transition: opacity 0.12s ease;
            }}
            section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-ask_del_"]):hover [class*="st-key-ask_del_"],
            section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-ask_del_"]):focus-within [class*="st-key-ask_del_"] {{
              opacity: 1;
              pointer-events: auto;
            }}
          }}
          /* Touch / coarse pointer: faint persistent hit target */
          @media (hover: none), (pointer: coarse) {{
            section[data-testid="stSidebar"] [class*="st-key-ask_del_"]:not([class*="st-key-ask_del_confirm_"]) {{
              opacity: 0.35;
            }}
          }}
          /* Confirm step always visible */
          section[data-testid="stSidebar"] [class*="st-key-ask_del_confirm_"] {{
            opacity: 1 !important;
            pointer-events: auto !important;
          }}
          section[data-testid="stSidebar"] .stCaption,
          section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{
            font-family: var(--v2g-font-body) !important;
            font-size: var(--v2g-size-sidebar-caption) !important;
            color: var(--v2g-text-on-dark) !important;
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
            padding: 1.75rem 1.5rem 1.5rem;
            background:
              radial-gradient(
                ellipse 55% 80% at 100% 0%,
                rgba(153, 246, 228, 0.14) 0%,
                transparent 55%
              ),
              linear-gradient(
                135deg,
                {HERO_BG_START} 0%,
                {HERO_BG_START} 42%,
                {HERO_BG_END} 100%
              );
            color: {HERO_TEXT};
            overflow: hidden;
            border-bottom: 1px solid rgba(148, 163, 184, 0.22);
          }}
          .v2g-hero::before {{
            content: "";
            position: absolute;
            inset: auto -10% -40% auto;
            width: 55%;
            height: 90%;
            background: radial-gradient(
              circle at center,
              rgba(153, 246, 228, 0.10) 0%,
              transparent 70%
            );
            pointer-events: none;
            z-index: 0;
          }}
          .v2g-hero-grid {{
            display: grid;
            grid-template-columns: minmax(0, 1.4fr) minmax(14rem, 0.85fr);
            gap: 1.5rem 2rem;
            align-items: start;
            position: relative;
            z-index: 1;
          }}
          .v2g-hero-row {{
            display: flex;
            align-items: flex-start;
            gap: 1rem;
            position: relative;
            z-index: 1;
          }}
          .v2g-hero-logo-wrap {{
            flex: 0 0 auto;
            padding-top: 0.15rem;
          }}
          .v2g-hero-logo {{
            display: block;
            width: 64px;
            height: auto;
            filter: brightness(0) invert(1);
            opacity: 0.95;
          }}
          .v2g-hero-inner {{
            position: relative;
            z-index: 1;
            max-width: 40rem;
            flex: 1 1 auto;
          }}
          .v2g-hero-brand {{
            font-family: var(--v2g-font-display);
            font-size: var(--v2g-size-hero);
            font-weight: 650;
            letter-spacing: -0.02em;
            color: {HERO_TEXT} !important;
            line-height: 1.15;
            margin: 0;
          }}
          .v2g-hero-sub {{
            font-family: var(--v2g-font-body);
            font-size: {SIZE_BODY};
            color: {HERO_TEXT_MUTED} !important;
            max-width: 46ch;
            margin: 0.4rem 0 0;
            line-height: 1.5;
          }}
          .v2g-hero-caption {{
            font-family: var(--v2g-font-body);
            font-size: var(--v2g-size-caption);
            color: rgba(203, 213, 225, 0.88) !important;
            margin: 0.75rem 0 0;
          }}
          .v2g-hero-accent {{
            display: inline-block;
            width: 2.25rem;
            height: 3px;
            margin-top: 0.85rem;
            border-radius: 2px;
            background: {FUSE_BLUE};
          }}
          .v2g-hero-aside {{
            display: flex;
            flex-direction: column;
            gap: 0.85rem;
            min-width: 0;
          }}
          .v2g-hero-ctas {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
          }}
          .v2g-hero-cta {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-family: var(--v2g-font-body);
            font-size: 0.875rem;
            font-weight: 600;
            text-decoration: none !important;
            border-radius: 8px;
            padding: 0.55rem 0.95rem;
            line-height: 1.2;
            border: 1px solid rgba(148, 163, 184, 0.35);
            color: {HERO_TEXT} !important;
            background: rgba(248, 250, 252, 0.08);
            transition: background 0.12s ease, border-color 0.12s ease;
          }}
          .v2g-hero-cta:hover {{
            background: rgba(248, 250, 252, 0.16);
            border-color: {HERO_ACCENT};
            color: {HERO_TEXT} !important;
          }}
          .v2g-hero-cta-primary {{
            background: {FUSE_BLUE};
            border-color: {FUSE_BLUE};
            color: #FFFFFF !important;
          }}
          .v2g-hero-cta-primary:hover {{
            background: {PRIMARY_BRIGHT};
            border-color: {PRIMARY_BRIGHT};
            color: #FFFFFF !important;
          }}
          .v2g-hero-kpis {{
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 0.5rem;
          }}
          .v2g-hero-kpi {{
            background: rgba(248, 250, 252, 0.07);
            border: 1px solid rgba(148, 163, 184, 0.28);
            border-radius: 10px;
            padding: 0.55rem 0.7rem;
            backdrop-filter: blur(8px);
            -webkit-backdrop-filter: blur(8px);
          }}
          .v2g-hero-kpi-label {{
            font-family: var(--v2g-font-body);
            font-size: 0.7rem;
            font-weight: 600;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            color: {HERO_TEXT_MUTED};
            margin: 0;
          }}
          .v2g-hero-kpi-value {{
            font-family: var(--v2g-font-body);
            font-size: 1.35rem;
            font-weight: 700;
            color: {HERO_TEXT};
            margin: 0.15rem 0 0;
            line-height: 1.1;
          }}

          /* Primary CTA — FUSE blue; white label (8.59:1) */
          div.stButton > button[kind="primary"],
          button[data-testid="baseButton-primary"],
          div.stButton > button[data-testid="baseButton-primary"] {{
            background-color: var(--v2g-fuse-blue) !important;
            border-color: var(--v2g-fuse-blue) !important;
            color: #FFFFFF !important;
          }}
          div.stButton > button[kind="primary"]:hover,
          button[data-testid="baseButton-primary"]:hover,
          div.stButton > button[data-testid="baseButton-primary"]:hover {{
            background-color: {PRIMARY_BRIGHT} !important;
            border-color: {PRIMARY_BRIGHT} !important;
            color: #FFFFFF !important;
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
            color: var(--v2g-fuse-blue);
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
            border-left: 3px solid var(--v2g-teal);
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
            color: var(--v2g-teal);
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
            line-height: 1.65;
            margin: 0.35rem 0 0.85rem 0;
            font-family: var(--v2g-font-body) !important;
            font-weight: 400;
            letter-spacing: 0.005em;
          }}
          .v2g-answer p,
          .v2g-answer li,
          .v2g-answer ul,
          .v2g-answer ol {{
            margin: 0 0 0.65rem 0;
            font-family: var(--v2g-font-body) !important;
          }}
          .v2g-answer strong {{
            font-weight: 650;
          }}
          .v2g-answer code {{
            font-family: var(--v2g-font-mono) !important;
            font-size: 0.92em;
          }}

          .v2g-source-row {{
            background: var(--v2g-surface);
            border: 1px solid var(--v2g-border);
            border-radius: 8px;
            padding: 0.7rem 0.85rem;
            margin: 0.45rem 0;
            font-family: var(--v2g-font-body) !important;
          }}
          .v2g-source-row strong {{
            font-family: var(--v2g-font-body) !important;
            font-weight: 600;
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
            font-family: var(--v2g-font-body) !important;
          }}
          .v2g-source-meta {{
            color: var(--v2g-text-muted);
            font-size: var(--v2g-size-source-meta);
            font-family: var(--v2g-font-body) !important;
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
          /* Ask ChatGPT-style split: chat left, source drawer right */
          .v2g-ask-side-panel {{
            position: sticky;
            top: 0.5rem;
            background: var(--v2g-surface);
            border: 1px solid var(--v2g-border);
            border-radius: 10px;
            padding: 0.85rem 1rem 1rem 1rem;
            min-height: 18rem;
          }}
          .v2g-ask-side-panel h3 {{
            margin: 0 0 0.55rem 0;
            font-size: 1.05rem;
            font-family: var(--v2g-font-display);
            color: var(--v2g-text);
          }}
          .v2g-ask-side-title {{
            font-weight: 650;
            font-size: 0.98rem;
            line-height: 1.35;
            margin: 0 0 0.35rem 0;
            color: var(--v2g-text);
            font-family: var(--v2g-font-body);
          }}
          .v2g-ask-side-snippet {{
            background: rgba(15, 23, 42, 0.04);
            border-left: 3px solid var(--v2g-cite);
            border-radius: 0 6px 6px 0;
            padding: 0.65rem 0.75rem;
            margin: 0.65rem 0 0.85rem 0;
            color: var(--v2g-text);
            font-size: var(--v2g-size-source-meta);
            line-height: 1.5;
            font-style: normal;
            max-height: 14rem;
            overflow-y: auto;
          }}
          .v2g-ask-side-note {{
            color: var(--v2g-text-muted);
            font-size: var(--v2g-size-caption);
            margin: 0.55rem 0 0.35rem 0;
          }}
          .v2g-source-row.v2g-source-active {{
            border-color: var(--v2g-cite);
            box-shadow: inset 3px 0 0 var(--v2g-cite);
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

          /* Ask chat bubbles — Source Sans 3 body, Plex Mono for code/cites */
          [data-testid="stChatMessage"] {{
            background: var(--v2g-surface) !important;
            border: 1px solid var(--v2g-border) !important;
            border-radius: 8px !important;
            padding: 0.85rem 1rem !important;
            margin: 0.55rem 0 !important;
            font-family: var(--v2g-font-body) !important;
          }}
          [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
            background: var(--v2g-surface-subtle) !important;
            border-color: var(--v2g-border) !important;
          }}
          [data-testid="stChatMessage"] p,
          [data-testid="stChatMessage"] li,
          [data-testid="stChatMessage"] span,
          [data-testid="stChatMessage"] .stMarkdown {{
            font-size: {SIZE_BODY} !important;
            line-height: 1.6 !important;
            color: var(--v2g-text) !important;
            font-family: var(--v2g-font-body) !important;
          }}
          [data-testid="stChatMessage"] code,
          [data-testid="stChatMessage"] pre {{
            font-family: var(--v2g-font-mono) !important;
          }}
          /* References expander under Ask answers */
          [data-testid="stExpander"] summary,
          [data-testid="stExpander"] p,
          [data-testid="stExpander"] .stMarkdown {{
            font-family: var(--v2g-font-body) !important;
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
            font-size: 1rem !important;
          }}

          @media (max-width: 768px) {{
            .v2g-hero {{
              margin: 0 0 1rem 0;
              padding: 1.25rem 1rem 1.15rem;
            }}
            .v2g-hero-grid {{
              grid-template-columns: 1fr;
              gap: 1.1rem;
            }}
            .v2g-hero-kpis {{
              grid-template-columns: repeat(2, minmax(0, 1fr));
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
    """Compact sidebar brand: logo + short serif name. Nav is Streamlit multipage."""
    tinted = _tinted_logo_png(PRIMARY_SOFT, size=280)
    used_logo = False
    if tinted is not None and hasattr(st, "logo"):
        try:
            from io import BytesIO

            st.logo(BytesIO(tinted), size="large")
            used_logo = True
        except Exception:  # noqa: BLE001
            used_logo = False
    if not used_logo:
        render_logo(width=120, location="sidebar", fallback_text="Fuse Power")
    # Appears below multipage nav (Streamlit order: logo → nav → script). Keep short.
    st.sidebar.markdown(
        '<p class="v2g-sidebar-brand">V2G Intelligence</p>',
        unsafe_allow_html=True,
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
        "Policy, standards, and funding for vehicle-to-grid — "
        "mapped across jurisdictions and ready to explore."
    ),
    kpis: Optional[dict[str, Any]] = None,
) -> None:
    """Brand-first hero on sidebar navy: logo, copy, optional glass KPIs.

    CTAs are Streamlit buttons in Dashboard.py (st.switch_page) — not HTML <a>
    links, which would open a new browser tab on Windows.

    Single HTML block (no st.columns) so Streamlit cannot break the hero wrapper
    and leave light title text on the page wash.
    """
    from html import escape

    cap = escape(backend_caption())
    sub = escape(subtitle)
    logo_html = '<span class="v2g-logo-fallback-inline">Fuse Power</span>'
    # White-tinted logo for navy hero (CSS also inverts as fallback)
    tinted = _tinted_logo_png("#FFFFFF", size=128)
    if tinted is None:
        tinted = _tinted_logo_png(PRIMARY_SOFT, size=128)
    if tinted is not None:
        b64 = base64.b64encode(tinted).decode("ascii")
        logo_html = (
            f'<img class="v2g-hero-logo" src="data:image/png;base64,{b64}" '
            'alt="Fuse" width="64" height="auto" />'
        )

    kpi = kpis or {}
    chips = [
        ("Sources", kpi.get("sources")),
        ("Documents", kpi.get("documents")),
        ("Time-sensitive", kpi.get("time_sensitive")),
        ("Expiring 90d", kpi.get("expiring_90d")),
    ]
    kpi_html = ""
    if any(v is not None for _, v in chips):
        cells = []
        for label, val in chips:
            if val is None:
                continue
            cells.append(
                "<div class='v2g-hero-kpi'>"
                f"<p class='v2g-hero-kpi-label'>{escape(label)}</p>"
                f"<p class='v2g-hero-kpi-value'>{escape(str(val))}</p>"
                "</div>"
            )
        kpi_html = f"<div class='v2g-hero-kpis'>{''.join(cells)}</div>"

    st.markdown(
        f"""
        <div class="v2g-hero">
          <div class="v2g-hero-grid">
            <div class="v2g-hero-row">
              <div class="v2g-hero-logo-wrap">{logo_html}</div>
              <div class="v2g-hero-inner">
                <p class="v2g-hero-brand">V2G Intelligence</p>
                <p class="v2g-hero-sub">{sub}</p>
                <p class="v2g-hero-caption">{cap}</p>
                <span class="v2g-hero-accent" aria-hidden="true"></span>
              </div>
            </div>
            <div class="v2g-hero-aside">
              {kpi_html}
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def apply_cloud_secrets_to_environ() -> None:
    """Copy Streamlit Cloud ``st.secrets`` flat keys into ``os.environ`` if unset.

    Community Cloud injects secrets via ``st.secrets``, while Ask/RAG/db read
    ``os.getenv``. Local ``.env`` / shell env still win when already set.
    """
    import os

    try:
        secrets = st.secrets
    except Exception:  # noqa: BLE001 — no secrets.toml / not on Cloud
        return
    # Top-level string keys only (ignore nested [sections] for now).
    try:
        items = list(secrets.items())
    except Exception:  # noqa: BLE001
        return
    for key, value in items:
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        if not value.strip():
            continue
        if not os.environ.get(key, "").strip():
            os.environ[key] = value.strip()


def bootstrap(
    page_title: str,
    *,
    watermark_enabled: bool = True,
    watermark_position: str = "center",
    watermark_tile: bool = False,
    watermark_opacity: float = 0.06,
    watermark_color: str = TEAL,
) -> None:
    """Page config + CSS + watermark + sidebar + DB gate. Call once per page."""
    apply_page_config(page_title)
    apply_cloud_secrets_to_environ()
    inject_css()
    watermark(
        enabled=watermark_enabled,
        color=watermark_color,
        opacity=watermark_opacity,
        position=watermark_position,
        tile=watermark_tile,
    )
    sidebar_chrome()
    require_db()
