"""Shared Fuse teal/slate chrome for the V2G Streamlit UI.

Colours, type, and chart tokens are named constants. CSS covers only what
Streamlit 1.4x ``config.toml`` cannot (hero, cites, chips, chat, ask-example
scoping). Also bridges ``st.secrets`` into ``os.environ`` for Cloud/Render.
"""

from __future__ import annotations

import base64
from datetime import date, datetime, timezone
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
# Colour tokens
# ---------------------------------------------------------------------------
# Primary = teal (matches charts). Pure #0000FF made live buttons look unfinished.
TEAL = "#0F766E"
TEAL_BRIGHT = "#14B8A6"
TEAL_SOFT = "#99F6E4"  # logo/links on dark sidebar (14.16:1 on #0F172A)
PRIMARY = TEAL
PRIMARY_BRIGHT = "#0D9488"  # teal hover
PRIMARY_SOFT = TEAL_SOFT
# Kept for any legacy CSS references; do not use as UI primary.
FUSE_BLUE = TEAL
BG = "#F8FAFC"
SURFACE = "#FFFFFF"
SIDEBAR_BG = "#0F172A"
TEXT = "#0F172A"
TEXT_MUTED = "#475569"
TEXT_ON_DARK = "#CBD5E1"
TEXT_ON_PRIMARY = "#FFFFFF"
BORDER = "#E2E8F0"
SUCCESS = "#047857"
WARNING = "#B45309"
ERROR = "#B91C1C"
CITE = TEAL
TAG_BG = "rgba(15, 118, 110, 0.12)"
TAG_BORDER = "rgba(15, 118, 110, 0.25)"
DATE_CHIP = TEXT_MUTED
EXPIRED_OPACITY = "0.72"
SURFACE_SUBTLE = "#F1F5F9"
WATERMARK_DEFAULT_OPACITY = 0.22

# Dashboard hero — match sidebar navy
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
    "#2DD4BF",
    "#334155",
    "#94A3B8",
    "#F59E0B",
    "#0EA5A4",
    "#0369A1",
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

# Inter = UI / body / chat. Source Serif 4 = Ask page title (+ brand marks).
# JetBrains Mono = citation markers / code.
FONT_DISPLAY = '"Source Serif 4", "Iowan Old Style", Georgia, serif'
FONT_BODY = '"Inter", system-ui, -apple-system, "Segoe UI", sans-serif'
FONT_CHAT = FONT_BODY
FONT_MONO = '"JetBrains Mono", "IBM Plex Mono", "Cascadia Mono", Menlo, Consolas, monospace'
FONT_GOOGLE_IMPORT = (
    "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700"
    "&family=Source+Serif+4:opsz,wght@8..60,500;8..60,600;8..60,700"
    "&family=JetBrains+Mono:wght@400;500;700"
    "&family=IBM+Plex+Mono:wght@400;500;700&display=swap"
)

# Layout / radius / spacing tokens (Ask reading column + chrome)
ASK_COLUMN_MAX = "760px"
ASK_ANSWER_MEASURE = "68ch"
RADIUS_SM = "6px"
RADIUS_MD = "10px"
RADIUS_LG = "14px"
SPACE_1 = "0.25rem"
SPACE_2 = "0.5rem"
SPACE_3 = "0.75rem"
SPACE_4 = "1rem"
TEAL_50 = "#F0FDFA"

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
    opacity: float = WATERMARK_DEFAULT_OPACITY,
    size: str = "min(42vw, 520px)",
    position: str = "center",
    rotate: float = 0,
    tile: bool = False,
    *,
    show_badge: bool = True,
) -> None:
    """Inject a clearly visible Fuse watermark under main content (pointer-events: none).

    Uses ``mask-image`` so the mark is tinted with ``color`` (default teal).
    Default opacity ~0.22 is intentionally readable. Optional corner badge stays
    full-strength so the brand remains visible over dense charts/cards.
    Positions: center | bottom right | top right.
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
              .v2g-brand-badge { display: none !important; }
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
        opacity = max(0.12, min(opacity, 0.18))
        size = "180px"
        rotate = -18.0 if rotate == 0 else rotate
        repeat = "repeat"
        mask_pos = "center"
    else:
        repeat = "no-repeat"

    rotate_rule = f"transform: rotate({rotate}deg);" if rotate else ""
    badge_html = ""
    if show_badge:
        badge_html = f"""
        <div class="v2g-brand-badge" aria-hidden="true">
          <img src="{uri}" alt="" />
          <span>Powered by FUSE</span>
        </div>
        """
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
          section.main,
          [data-testid="stMain"],
          [data-testid="stSidebar"],
          header[data-testid="stHeader"] {{
            position: relative;
            z-index: 1;
          }}
          .v2g-brand-badge {{
            position: fixed;
            right: 20px;
            bottom: 16px;
            z-index: 999;
            display: flex;
            align-items: center;
            gap: 8px;
            background: {SIDEBAR_BG};
            color: #fff;
            padding: 6px 12px 6px 8px;
            border-radius: 999px;
            font: 600 12px {FONT_BODY};
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.25);
            pointer-events: none;
          }}
          .v2g-brand-badge img {{
            height: 22px;
            width: auto;
            display: block;
            filter: brightness(0) invert(1);
          }}
          @media (max-width: 420px) {{
            div[data-testid="stAppViewContainer"]::before {{
              -webkit-mask-size: min(70vw, 280px);
              mask-size: min(70vw, 280px);
              opacity: {max(0.16, opacity - 0.02)};
            }}
            .v2g-brand-badge span {{ display: none; }}
          }}
        </style>
        {badge_html}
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


def format_display_date(val: Any, *, empty: str = "—") -> str:
    """Human-readable calendar date; hide unix epochs and empty noise."""
    if val is None or val == "":
        return empty
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    if isinstance(val, (int, float)):
        # Treat large numbers as unix seconds / ms
        n = float(val)
        if n > 1e11:  # milliseconds
            n = n / 1000.0
        if n > 1e9:  # seconds since epoch
            try:
                return datetime.fromtimestamp(n, tz=timezone.utc).date().isoformat()
            except (OverflowError, OSError, ValueError):
                return empty
        return empty
    text = str(val).strip()
    if not text or text.lower() in {"none", "null", "nat", "nan"}:
        return empty
    if text.isdigit():
        try:
            return format_display_date(int(text), empty=empty)
        except (TypeError, ValueError):
            return empty
    # ISO / SQL datetime prefix
    head = text[:10]
    try:
        return date.fromisoformat(head).isoformat()
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(text[:19], fmt).date().isoformat()
        except ValueError:
            continue
    return text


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


def _ensure_plotly_template() -> None:
    """Register shared Plotly template once so charts match Inter/teal chrome."""
    try:
        import plotly.graph_objects as go
        import plotly.io as pio
    except Exception:  # noqa: BLE001
        return
    try:
        if "v2g" in pio.templates:
            pio.templates.default = "v2g"
            return
    except Exception:  # noqa: BLE001
        pass
    try:
        pio.templates["v2g"] = go.layout.Template(
            layout=dict(
                font=dict(family="Inter, sans-serif", size=13, color=SLATE_700),
                title=dict(
                    font=dict(family="Source Serif 4, serif", size=16, color=TEXT)
                ),
                colorway=list(CHART_COLORS),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                xaxis=dict(gridcolor=BORDER, zeroline=False),
                yaxis=dict(gridcolor=BORDER, zeroline=False),
                margin=dict(l=10, r=10, t=40, b=10),
                hoverlabel=dict(
                    bgcolor=TEXT,
                    font=dict(size=12, family="Inter, sans-serif", color=SURFACE),
                ),
            )
        )
        pio.templates.default = "v2g"
    except Exception:  # noqa: BLE001
        return


def apply_plotly_theme(fig: Any, *, height: Optional[int] = None) -> Any:
    """Apply the shared Plotly layout from design tokens. Returns fig."""
    _ensure_plotly_template()
    fig.update_layout(
        template="v2g",
        showlegend=getattr(fig.layout, "showlegend", None),
        margin=dict(l=12, r=12, t=52, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color=SLATE_700, size=13),
        title_font=dict(family="Source Serif 4, serif", size=16, color=TEXT),
        hoverlabel=dict(
            bgcolor=TEXT,
            font_size=12,
            font_family="Inter, sans-serif",
            font_color=SURFACE,
        ),
        height=height,
        colorway=list(CHART_COLORS),
    )
    return fig


def plotly_chart(fig: Any, **kwargs: Any) -> Any:
    """``st.plotly_chart`` with theme=None so Streamlit does not override v2g."""
    kwargs.setdefault("theme", None)
    kwargs.setdefault("use_container_width", True)
    return st.plotly_chart(fig, **kwargs)


def inject_css() -> None:
    """CSS beyond Streamlit 1.4x config: hero, cites/chips, chat, scoped ask examples."""
    _ensure_plotly_template()
    st.markdown(
        f"""
        <style>
          /* Webfonts from Google Fonts CDN (must load or UI falls back to Times) */
          @import url('{FONT_GOOGLE_IMPORT}');

          /* Inter everywhere for UI/body; Source Serif reserved for Ask title + brand marks */
          html, body, .stApp, button, input, textarea, select,
          [data-testid="stMarkdownContainer"],
          [data-testid="stWidgetLabel"],
          [role="tab"],
          [data-baseweb="tab"],
          .stCaption, .stText, label,
          h1, h2, h3, h4, h5, h6 {{
            font-family: {FONT_BODY} !important;
          }}
          .v2g-ask-title,
          .v2g-page-title,
          .v2g-hero-brand,
          .v2g-sidebar-brand,
          .v2g-logo-fallback,
          .v2g-logo-fallback-inline {{
            font-family: {FONT_DISPLAY} !important;
            letter-spacing: -0.01em;
          }}
          code, pre, kbd, [data-testid="stMetricValue"], .v2g-cite {{
            font-family: {FONT_MONO} !important;
          }}

          /* Quiet page wash — watermark sits above this, under content */
          .stApp {{
            background: linear-gradient(165deg, {BG} 0%, {SURFACE_SUBTLE} 55%, #E8EEF4 100%);
          }}

          :root {{
            --v2g-primary: {PRIMARY};
            --v2g-fuse-blue: {PRIMARY};
            --v2g-teal: {TEAL};
            --v2g-teal-50: {TEAL_50};
            --v2g-primary-bright: {PRIMARY_BRIGHT};
            --v2g-primary-soft: {PRIMARY_SOFT};
            --v2g-font-chat: {FONT_CHAT};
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
            --v2g-ask-column-max: {ASK_COLUMN_MAX};
            --v2g-ask-answer-measure: {ASK_ANSWER_MEASURE};
            --v2g-radius-sm: {RADIUS_SM};
            --v2g-radius-md: {RADIUS_MD};
            --v2g-radius-lg: {RADIUS_LG};
            --v2g-space-1: {SPACE_1};
            --v2g-space-2: {SPACE_2};
            --v2g-space-3: {SPACE_3};
            --v2g-space-4: {SPACE_4};
          }}

          /* Let tall pages (Home/Ask/tables) scroll fully on laptop viewports.
             Extra bottom padding clears the fixed "Powered by FUSE" badge. */
          html, body {{
            height: auto !important;
            min-height: 100%;
            overflow-x: hidden;
          }}
          .stApp, div[data-testid="stAppViewContainer"] {{
            overflow-x: hidden;
            overflow-y: auto !important;
          }}
          section.main,
          [data-testid="stMain"],
          [data-testid="stMain"] > div {{
            overflow: visible !important;
          }}
          .block-container {{
            padding-top: 1.1rem;
            padding-bottom: 6rem;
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

          /* Dataframe horizontal scrollbar sits under cells (not over the last row).
             Glide otherwise paints the bar across the bottom readable row. */
          [data-testid="stDataFrame"] {{
            margin-bottom: 0.35rem;
          }}
          [data-testid="stDataFrame"] [data-testid="stDataFrameResizable"] {{
            box-sizing: border-box !important;
            padding-bottom: 18px !important;
          }}
          [data-testid="stDataFrame"] > div {{
            box-sizing: border-box !important;
            padding-bottom: 4px !important;
          }}
          /* Soft info empty states — teal wash, never harsh warning yellow. */
          [data-testid="stAlert"][kind="info"],
          .stAlert[data-baseweb="notification"][kind="info"],
          div[data-testid="stNotification"][kind="info"] {{
            background: rgba(15, 118, 110, 0.08) !important;
            border-color: rgba(15, 118, 110, 0.28) !important;
            color: var(--v2g-text) !important;
          }}

          /* —— Sidebar chrome: Inter for nav/labels; serif brand only —— */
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
          /* Material Symbols often fail → raw "keyboard_arrow_down" / "thumbs_up".
             Hide glyph text app-wide; CSS chevron on expanders; feedback uses text buttons. */
          [data-testid="stIconMaterial"] {{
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
            speak: never;
          }}
          [data-testid="stExpander"] summary [data-testid="stIconMaterial"] {{
            margin-right: 0.35rem !important;
          }}
          [data-testid="stExpander"] summary [data-testid="stIconMaterial"]::before {{
            content: "▸";
            font-size: 0.85rem !important;
            font-family: var(--v2g-font-body) !important;
            font-weight: 700 !important;
            color: var(--v2g-text-muted) !important;
            position: absolute;
            left: 0;
            top: 50%;
            transform: translateY(-50%);
            speak: never;
          }}
          section[data-testid="stSidebar"] [data-testid="stExpander"] summary [data-testid="stIconMaterial"]::before {{
            color: {BG} !important;
          }}
          [data-testid="stExpander"] details[open] > summary [data-testid="stIconMaterial"]::before {{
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
            background: {TEAL_BRIGHT};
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
            background: {TEAL};
            border-color: {TEAL};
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

          /* Primary CTA — teal; white label */
          div.stButton > button[kind="primary"],
          button[data-testid="baseButton-primary"],
          div.stButton > button[data-testid="baseButton-primary"] {{
            background-color: var(--v2g-teal) !important;
            border-color: var(--v2g-teal) !important;
            color: #FFFFFF !important;
          }}
          div.stButton > button[kind="primary"]:hover,
          button[data-testid="baseButton-primary"]:hover,
          div.stButton > button[data-testid="baseButton-primary"]:hover {{
            background-color: {PRIMARY_BRIGHT} !important;
            border-color: {PRIMARY_BRIGHT} !important;
            color: #FFFFFF !important;
          }}
          /* Tabs — teal selected, Inter weight */
          button[role="tab"],
          [data-baseweb="tab"] {{
            font-family: {FONT_BODY} !important;
            font-weight: 500 !important;
            color: {TEXT_MUTED} !important;
          }}
          button[role="tab"][aria-selected="true"],
          [data-baseweb="tab"][aria-selected="true"] {{
            color: {TEAL} !important;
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
          /* Ask answers — chatbot-readable Inter, left-aligned (never justified).
             WCAG / MITRE chatbot playbooks: ragged-right, ~45–75ch, ~1.5+ leading. */
          .v2g-answer,
          .v2g-answer * {{
            font-family: "Inter", system-ui, -apple-system, "Segoe UI", sans-serif !important;
          }}
          .v2g-answer {{
            max-width: var(--v2g-ask-answer-measure);
            width: 100%;
            color: var(--v2g-text);
            font-size: 1rem;
            line-height: 1.6;
            margin: 0.2rem 0 0.55rem 0;
            font-weight: 400;
            letter-spacing: 0.01em;
            text-align: left;
            text-wrap: pretty;
            hyphens: none;
            word-break: normal;
            overflow-wrap: break-word;
          }}
          .v2g-answer p,
          .v2g-answer li,
          .v2g-answer ul,
          .v2g-answer ol {{
            margin: 0 0 0.75rem 0;
            text-align: left;
          }}
          .v2g-answer p:last-child,
          .v2g-answer ul:last-child,
          .v2g-answer ol:last-child {{
            margin-bottom: 0;
          }}
          .v2g-answer h1,
          .v2g-answer h2,
          .v2g-answer h3,
          .v2g-answer h4,
          .v2g-answer h5,
          .v2g-answer h6 {{
            font-family: "Inter", system-ui, -apple-system, "Segoe UI", sans-serif !important;
            font-weight: 600;
            letter-spacing: -0.01em;
            text-align: left;
          }}
          .v2g-answer strong {{
            font-weight: 600;
          }}
          .v2g-answer code,
          .v2g-answer pre,
          .v2g-answer kbd {{
            font-family: var(--v2g-font-mono) !important;
            font-size: 0.92em;
          }}
          /* Quiet classification caption under the answer (reference: same face, muted). */
          .v2g-answer-match {{
            max-width: var(--v2g-ask-answer-measure);
            margin: 0.15rem 0 0.85rem 0;
            padding: 0;
            color: {SLATE_700};
            font-family: "Inter", system-ui, -apple-system, "Segoe UI", sans-serif !important;
            font-size: 0.9375rem;
            font-weight: 400;
            line-height: 1.5;
            letter-spacing: 0.01em;
            text-align: left;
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
          /* Superscript-style citation chips — JetBrains Mono */
          .v2g-cite {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 1.1rem;
            height: 1.1rem;
            padding: 0 0.28rem;
            margin: 0 0.12rem 0 0.08rem;
            border-radius: var(--v2g-radius-sm);
            background: rgba(15, 118, 110, 0.12);
            color: var(--v2g-cite);
            border: 1px solid rgba(15, 118, 110, 0.28);
            font-family: var(--v2g-font-mono) !important;
            font-weight: 600;
            font-size: 0.68em;
            line-height: 1;
            vertical-align: super;
            position: relative;
            top: -0.15em;
          }}
          .v2g-source-row .v2g-cite {{
            vertical-align: middle;
            top: 0;
            font-size: 0.75rem;
            min-width: 1.35rem;
            height: 1.35rem;
            margin-right: 0.4rem;
            background: var(--v2g-cite);
            color: var(--v2g-text-on-primary);
            border-color: var(--v2g-cite);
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
          /* Ask split layout: chat left, source drawer right */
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

          /* Ask chat — Inter body; JetBrains Mono cites. Calm research bubbles. */
          [data-testid="stChatMessage"],
          [data-testid="stChatMessage"] *,
          [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"],
          [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] *,
          [data-testid="stChatMessage"] .stMarkdown,
          [data-testid="stChatMessage"] .stMarkdown *,
          [data-testid="stChatMessage"] .v2g-answer,
          [data-testid="stChatMessage"] .v2g-answer *,
          [data-testid="stChatInput"] textarea {{
            font-family: "Inter", system-ui, -apple-system, "Segoe UI", sans-serif !important;
            font-feature-settings: "cv11", "ss01";
          }}
          [data-testid="stChatMessage"] code,
          [data-testid="stChatMessage"] pre,
          [data-testid="stChatMessage"] kbd,
          [data-testid="stChatMessage"] .v2g-answer code,
          [data-testid="stChatMessage"] .v2g-cite {{
            font-family: var(--v2g-font-mono) !important;
          }}
          [data-testid="stChatMessage"] {{
            background: rgba(255, 255, 255, 0.98) !important;
            border: 1px solid var(--v2g-border) !important;
            border-radius: var(--v2g-radius-lg) !important;
            padding: 14px 18px !important;
            margin: 0.55rem 0 !important;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
            backdrop-filter: blur(2px);
            -webkit-backdrop-filter: blur(2px);
            max-width: var(--v2g-ask-column-max);
          }}
          /* User bubble — teal-50 wash, right-leaning */
          [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
            background: {TEAL_50} !important;
            border-color: rgba(15, 118, 110, 0.22) !important;
            margin-left: auto !important;
            margin-right: 0 !important;
          }}
          /* Assistant — light surface */
          [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {{
            background: rgba(255, 255, 255, 0.98) !important;
            border-color: var(--v2g-border) !important;
          }}
          [data-testid="stChatMessage"] p,
          [data-testid="stChatMessage"] li,
          [data-testid="stChatMessage"] span,
          [data-testid="stChatMessage"] .stMarkdown,
          [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] {{
            font-size: 16px !important;
            line-height: 1.6 !important;
            color: var(--v2g-text) !important;
            text-align: left !important;
          }}
          [data-testid="stChatMessage"] .v2g-answer,
          [data-testid="stChatMessage"] .v2g-answer p,
          [data-testid="stChatMessage"] .v2g-answer li {{
            font-size: 16px !important;
            line-height: 1.6 !important;
            text-align: left !important;
          }}
          [data-testid="stChatMessage"] .v2g-answer-match {{
            font-size: 0.9375rem !important;
            line-height: 1.5 !important;
            color: {SLATE_700} !important;
            text-align: left !important;
          }}
          [data-testid="stChatMessage"] code,
          [data-testid="stChatMessage"] pre {{
            font-size: 13.5px !important;
          }}
          /* Sources expander under Ask answers — Inter, no Material name bleed */
          [data-testid="stExpander"] summary,
          [data-testid="stExpander"] summary *,
          [data-testid="stExpander"] p,
          [data-testid="stExpander"] .stMarkdown,
          [data-testid="stExpander"] .stMarkdown * {{
            font-family: "Inter", system-ui, -apple-system, "Segoe UI", sans-serif !important;
          }}
          [data-testid="stChatInput"] {{
            border-top: 1px solid var(--v2g-border) !important;
            padding-top: 0.75rem !important;
            border-radius: var(--v2g-radius-lg) !important;
            box-shadow: 0 4px 16px rgba(15, 23, 42, 0.08);
          }}
          [data-testid="stChatInput"] textarea {{
            border-radius: var(--v2g-radius-lg) !important;
            border: 1px solid #CBD5E1 !important;
            background: var(--v2g-surface) !important;
            font-size: 15.5px !important;
            line-height: 1.5 !important;
          }}
          [data-testid="stChatInput"] textarea::placeholder {{
            color: #94A3B8 !important;
          }}

          @media (prefers-reduced-motion: reduce) {{
            *, *::before, *::after {{
              animation-duration: 0.01ms !important;
              animation-iteration-count: 1 !important;
              transition-duration: 0.01ms !important;
              scroll-behavior: auto !important;
            }}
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


def inject_ask_css() -> None:
    """Ask-only layout: centered ~760px column, pinned composer, quiet toolbar."""
    st.markdown(
        f"""
        <style>
          /* Centered reading column — stop narrow inner squeeze */
          section.main .block-container {{
            max-width: var(--v2g-ask-column-max) !important;
            margin-left: auto !important;
            margin-right: auto !important;
            padding-left: 1.25rem !important;
            padding-right: 1.25rem !important;
          }}
          .v2g-ask-title {{
            font-family: var(--v2g-font-display) !important;
            font-size: 2rem !important;
            font-weight: 650 !important;
            letter-spacing: -0.02em;
            color: var(--v2g-text) !important;
            margin: 0.1rem 0 0.35rem 0 !important;
            line-height: 1.2 !important;
          }}
          .v2g-ask-sub {{
            font-family: var(--v2g-font-body) !important;
            font-size: 1rem;
            color: var(--v2g-text-muted);
            max-width: 58ch;
            margin: 0 0 1rem 0;
            line-height: 1.5;
          }}
          /* Quiet icon toolbar under answers */
          [class*="st-key-ask_fb_up_"] button,
          [class*="st-key-ask_fb_down_"] button,
          [class*="st-key-ask_copy_"] button {{
            min-height: 2rem !important;
            height: 2rem !important;
            width: 2.25rem !important;
            min-width: 2.25rem !important;
            padding: 0 !important;
            border-radius: var(--v2g-radius-sm) !important;
            border: 1px solid var(--v2g-border) !important;
            background: transparent !important;
            color: var(--v2g-text-muted) !important;
            font-size: 0.85rem !important;
            font-weight: 600 !important;
            box-shadow: none !important;
            line-height: 1 !important;
          }}
          [class*="st-key-ask_fb_up_"] button:hover,
          [class*="st-key-ask_fb_down_"] button:hover,
          [class*="st-key-ask_copy_"] button:hover {{
            border-color: rgba(15, 118, 110, 0.35) !important;
            color: var(--v2g-teal) !important;
            background: rgba(15, 118, 110, 0.06) !important;
          }}
          [class*="st-key-ask_fb_up_"] button[kind="primary"],
          [class*="st-key-ask_fb_down_"] button[kind="primary"],
          [class*="st-key-ask_fb_up_"] button[data-testid="baseButton-primary"],
          [class*="st-key-ask_fb_down_"] button[data-testid="baseButton-primary"] {{
            background: rgba(15, 118, 110, 0.12) !important;
            border-color: rgba(15, 118, 110, 0.4) !important;
            color: var(--v2g-teal) !important;
          }}
          /* Suggested / empty chips */
          .v2g-ask-examples {{
            border-style: solid !important;
            border-color: var(--v2g-border) !important;
            background: rgba(255, 255, 255, 0.72) !important;
            border-radius: var(--v2g-radius-md) !important;
            padding: {SPACE_3} {SPACE_4} !important;
          }}
          [class*="st-key-ask_ex_"] button,
          [class*="st-key-ask_follow_"] button {{
            border-radius: var(--v2g-radius-md) !important;
            font-size: 0.875rem !important;
            font-weight: 500 !important;
            border: 1px solid var(--v2g-border) !important;
            background: var(--v2g-surface) !important;
            color: var(--v2g-text) !important;
            min-height: 2.1rem !important;
          }}
          [class*="st-key-ask_ex_"] button:hover,
          [class*="st-key-ask_follow_"] button:hover {{
            border-color: rgba(15, 118, 110, 0.4) !important;
            color: var(--v2g-teal) !important;
          }}
          /* Pin composer to bottom of viewport */
          [data-testid="stBottom"],
          [data-testid="stChatInput"] {{
            position: sticky !important;
            bottom: 0 !important;
            z-index: 80 !important;
            background: linear-gradient(
              180deg,
              rgba(248, 250, 252, 0) 0%,
              {BG} 28%,
              {BG} 100%
            ) !important;
            padding-bottom: 0.65rem !important;
            max-width: var(--v2g-ask-column-max);
            margin-left: auto;
            margin-right: auto;
          }}
          [data-testid="stChatInput"] {{
            box-shadow: 0 -6px 18px rgba(15, 23, 42, 0.04) !important;
          }}
          /* When side panel open, allow wider shell */
          section.main:has(.v2g-ask-side-panel) .block-container {{
            max-width: 1100px !important;
          }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def ask_page_header(subtitle: str) -> None:
    """Ask title in Source Serif 4; supporting line in Inter."""
    from html import escape

    _brand_eyebrow()
    st.markdown(
        f'<h1 class="v2g-ask-title">Ask</h1>'
        f'<p class="v2g-ask-sub">{escape(subtitle)}</p>',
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
No passwords are stored in this repository.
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
    watermark_opacity: float = WATERMARK_DEFAULT_OPACITY,
    watermark_color: str = TEAL,
    watermark_badge: bool = True,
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
        show_badge=watermark_badge,
    )
    sidebar_chrome()
    require_db()
