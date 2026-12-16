import requests
from bs4 import BeautifulSoup, Comment, NavigableString, Tag
import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse, urlunparse

from dotenv import load_dotenv

if __package__:
    from ..database.connection import add_local_db_argument, get_database_connection
else:  # run as a script: python src/ingestion/endpoint_crawler.py
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    from src.database.connection import add_local_db_argument, get_database_connection

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Student Research Project; contact: sandeeprandhawa843@gmail.com)"
}

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "output")
OUTPUT_MD = os.path.join(OUTPUT_DIR, "endpoint_crawl.md")
OUTPUT_JSON = os.path.join(OUTPUT_DIR, "endpoint_crawl.json")
CRAWL_DELAY = 1
TIMEOUT = 30

DOCUMENT_FIELDS = [
    "DocCode", "EndpointId", "CanonicalUrl", "Title", "Publisher", "DocumentType", "Language",
    "IsTimeSensitive", "PublishedAt", "ValidFrom", "ValidTo", "ContentHash", "Etag", "LastModifiedHttp",
    "RetrievedAt", "CreatedAt", "UpdatedAt", "Version", "SupersedesVersion", "Status",
    "BlobStoragePath", "ClassificationConfidence", "Notes",
]
ENDPOINT_FIELDS = ["EndpointId", "LastFetchedAt", "LastFetchIsSuccessful", "LastFetchError"]

# Files are kept as links in RawText but never downloaded.
FILE_EXT_RE = re.compile(r"\.(pdf|docx?|xlsx?|xlsm|csv|pptx?|zip|rar|7z|txt|rtf|xml|json|kmz?|"
                         r"jpe?g|png|gif|svg|webp|ico|mp[34]|mov|avi|wav|ics|exe|msi|dmg)$", re.I)

# Page chrome: removed from RawText and never used for link discovery.
CHROME_TAGS = {"nav", "dialog"}
CHROME_ROLES = {"banner", "navigation", "contentinfo", "search", "dialog", "alertdialog", "menu", "menubar"}
# class/id words that always mark chrome
CHROME_WORDS = {"header", "footer", "masthead", "breadcrumb", "breadcrumbs", "skip", "cookie", "cookies",
                "consent", "popup", "modal", "offcanvas"}
# class/id words that mark chrome only when the element is mostly links (tabbed content
# components are often named "...navigation" too)
MENU_WORDS = {"nav", "navbar", "navigation", "menu", "menubar", "subnav", "sidebar", "toolbar"}
LINK_DENSITY = 0.5
PAGE_TAGS = {"html", "body", "main"}
# Site-wide chrome: menus inside these are site menus; menus elsewhere are side (section) menus.
SITE_CHROME_ROLES = {"banner", "contentinfo"}
SITE_CHROME_WORDS = {"header", "footer", "masthead", "breadcrumb", "breadcrumbs"}
# "header"/"footer" in a class name only mark page chrome when the element is not part of a
# content component (e.g. "cmp-accordion__header", "card-footer" are content).
PAGE_PART_WORDS = {"header", "footer"}
COMPONENT_WORDS = {"accordion", "card", "panel", "tab", "tabs", "item", "collapse", "collapsible", "toggle",
                   "faq", "table", "list", "column", "col", "grid", "block", "box", "title", "heading",
                   "modal", "dialog", "widget", "teaser", "tile", "article", "post", "entry", "content"}

# Redirect targets that are not content pages.
BLOCKED_URL_RE = re.compile(r"log[-_]?in|log[-_]?on|sign[-_]?in|signon|\bsso\b|saml|oauth|/auth\b|"
                            r"browser[-_]?check|captcha|challenge|cf[-_]chl|access[-_]?denied|verify[-_]?human",
                            re.I)
# Visually hidden (screen-reader only) class names. Matched as whole class names: utility classes
# such as "min-h-screen" are layout, not hidden text.
SR_ONLY_CLASS_RE = re.compile(r"^(?:sr-only|sr-only-focusable|visually-?hidden|visuallyhidden|"
                              r"screen-reader-(?:text|only)|element-invisible|hidden-accessible|a11y-hidden)$",
                              re.I)
# Cloudflare email obfuscation: the address is hex-encoded in data-cfemail or the link's #fragment.
CF_EMAIL_PATH = "/cdn-cgi/l/email-protection"

MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December|"
          "Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec")
INLINE_TAGS = {"a", "span", "strong", "b", "em", "i", "code", "br", "img", "small", "sup", "sub",
               "u", "abbr", "label", "font", "mark"}
BLOCK_TAGS = ["p", "div", "section", "article", "ul", "ol", "li", "table", "blockquote", "pre",
              "h1", "h2", "h3", "h4", "h5", "h6", "hr", "figure"]
TABLE_SEP_RE = re.compile(r"^\|(?: --- \|)+$", re.M)
TABLE_PLACEHOLDER = "[Table not extracted: see {url}]"
CONTENT_PLACEHOLDER = "[Content not extracted: see {url}]"
# Elements whose content is drawn by a plugin or script and has no text in the HTML.
OPAQUE_TAGS = ["iframe", "canvas", "object", "embed"]
# Images that carry information (rather than decoration) that only the picture shows.
INFO_IMAGE_WORDS = {"infographic", "chart", "graph", "diagram", "table", "map", "timeline", "flowchart",
                    "schedule", "screenshot"}
# Empty containers a script fills in after the page loads.
LOADER_WORDS = {"loading", "loader", "spinner", "skeleton"}
JS_SLOT_WORDS = LOADER_WORDS | {"calculator", "chart", "map"}
LOADING_TEXT_RE = re.compile(r"^\s*(loading\W*|please wait\W*|(please )?enable javascript.*|"
                             r"javascript (is )?required.*)$", re.I)
# Expand/collapse-all controls of accordions.
TOGGLE_ALL_RE = re.compile(r"^\s*((expand|collapse|show|hide|open|close) all\s*[|/]?\s*)+$", re.I)
# Toggle labels that are controls, not titles.
TOGGLE_WORD_RE = re.compile(r"^((read|show|see|view|load) (more|less)|next|previous|prev|close|open|menu|"
                            r"toggle\b.*|expand|collapse|more|less)$", re.I)

DATE_RE = (rf"(?:(?:{MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}"
           rf"|\d{{1,2}}\s+(?:{MONTHS})\.?,?\s+\d{{4}}"
           rf"|\d{{4}}-\d{{2}}-\d{{2}})")




# ---------------------------------------------------------------------------
# HTML -> Markdown
# ---------------------------------------------------------------------------
def strip_tags(text):
    """Some CMS templates leak escaped markup (e.g. <i data-sly-test=...>) into text nodes."""
    return re.sub(r"</?[a-zA-Z][^>]*>", "", text)


def resolve_href(node, base_url):
    """Absolute URL for a link (relative paths and #fragments joined to the page URL), or None."""
    href = (node.get("href") or "").strip()
    if not href or href.lower().startswith("javascript:"):
        return None
    # Spaces and parentheses (e.g. ELEC_SCHEDS_EV2%20(Sch).pdf) would end the markdown link target.
    return urljoin(base_url, href).replace(" ", "%20").replace("(", "%28").replace(")", "%29")


def emphasize(inner, marker):
    """Wrap text in ** or * so the result is valid Markdown: spaces stay outside the markers,
    nested markers of the same kind are dropped, and each line of a multi-line run is wrapped."""
    if marker == "**":
        inner = re.sub(r"(?<!\\)\*\*", "", inner)
    else:
        inner = re.sub(r"(?<![\\*])\*(?!\*)", "", inner)
    lines = inner.split("  \n")
    out = []
    for line in lines:
        core = line.strip()
        if not core:
            out.append(line)
            continue
        lead, trail = line[:len(line) - len(line.lstrip())], line[len(line.rstrip()):]
        out.append(f"{lead}{marker}{core}{marker}{trail}")
    return "  \n".join(out)


def inline_md(node, base_url):
    """Convert inline HTML (links, bold, italics, code) to markdown text."""
    if isinstance(node, Comment):
        return ""
    if isinstance(node, NavigableString):
        # Literal asterisks in the text (e.g. footnote marks) must not read as emphasis.
        return re.sub(r"\s+", " ", strip_tags(str(node))).replace("*", "\\*")
    if not isinstance(node, Tag):
        return ""

    inner = "".join(inline_md(c, base_url) for c in node.children)
    name = node.name

    if name in ("script", "style", "noscript", "svg"):
        return ""
    if name in ("strong", "b"):
        return emphasize(inner, "**") if inner.strip() else inner
    if name in ("em", "i"):
        return emphasize(inner, "*") if inner.strip() else inner
    if name == "code":
        return f"`{inner.strip()}`"
    if name == "br":
        return "  \n"
    if name == "a":
        href = resolve_href(node, base_url)
        text = re.sub(r"\s+", " ", inner).strip() or node.get("aria-label", "").strip() or href
        return f"[{text}]({href})" if href else (text or "")
    if name == "img":
        alt = node.get("alt", "").strip()
        return f"![{alt}]({urljoin(base_url, node.get('src', ''))})" if alt else ""
    return inner


def is_inline(node):
    if isinstance(node, Comment):
        return False
    if isinstance(node, NavigableString):
        return True
    return (isinstance(node, Tag) and node.name in INLINE_TAGS and not node.has_attr("data-table")
            and node.find(BLOCK_TAGS) is None)


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
def cell_md(content, base_url):
    """One table cell as single-line markdown (line breaks become <br>)."""
    if isinstance(content, str):
        content = BeautifulSoup(content, "html.parser")
    md = html_to_markdown(content, base_url)
    md = re.sub(r"\s*\n+\s*", "<br>", md.replace("  \n", "\n"))
    return md.replace("|", "\\|").strip()


def rows_to_md(rows):
    """Header row + body rows -> markdown table (short rows padded, empty rows dropped)."""
    rows = [r for r in rows if any(c.strip() for c in r)]
    if len(rows) < 1:
        return None
    ncols = max(len(r) for r in rows)
    rows = [list(r) + [""] * (ncols - len(r)) for r in rows]
    lines = ["| " + " | ".join(r) + " |" for r in rows]
    lines.insert(1, "|" + " --- |" * ncols)
    return "\n".join(lines)


def html_table_md(table, base_url):
    """A <table> element. colspan cells are repeated so every row has the same columns."""
    rows = []
    for tr in table.find_all("tr"):
        if tr.find_parent("table") is not table:  # rows of a nested table belong to that table
            continue
        row = []
        for td in tr.find_all(["th", "td"], recursive=False):
            text = cell_md(td, base_url)
            span = int(td.get("colspan", 1)) if str(td.get("colspan", 1)).isdigit() else 1
            row.extend([text] + [""] * (span - 1))
        rows.append(row)
    caption = table.find("caption")
    md = rows_to_md(rows)
    if not md and table.get_text(strip=True):
        md = TABLE_PLACEHOLDER.format(url=base_url)
    return [b for b in (cell_md(caption, base_url) if caption else None, md) if b]


CSV_CACHE = {}


def fetch_table_csv(url):
    """A JS table component can load its rows from a CSV file (commas in cells as &comma;)."""
    if url not in CSV_CACHE:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        try:
            text = resp.content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = resp.content.decode("cp1252")
        CSV_CACHE[url] = [row for row in csv.reader(io.StringIO(text))]
    return CSV_CACHE[url]


def data_table_md(node, base_url):
    """JS table component: the table is JSON in the data-table attribute, not <table> markup.

    The JSON holds either the cells column by column ("dialog") or a link to a CSV ("dam").
    """
    data = json.loads(node["data-table"])
    blocks = []
    if data.get("tableTitle"):
        level = int(data["titleFormat"][1]) if re.fullmatch(r"h[1-6]", data.get("titleFormat", "")) else 2
        blocks.append(f"{'#' * level} {data['tableTitle'].strip()}")
    if data.get("subtitle"):
        blocks.append(html_to_markdown(BeautifulSoup(data["subtitle"], "html.parser"), base_url))

    if data.get("sourceOfData") == "dam" or data.get("damPath"):
        csv_url = urljoin(base_url, data["damPath"])
        try:
            rows = [[cell_md(c, base_url) for c in row] for row in fetch_table_csv(csv_url)]
        except Exception as e:
            print(f"[table] FAILED to load {csv_url} -> {e}")
            rows = []
    else:
        cols = data.get("columnDetails") or []
        header = [cell_md(c.get("columnName", ""), base_url) for c in cols]
        height = max((len(c.get("rowDetails") or []) for c in cols), default=0)
        body = [[cell_md((c.get("rowDetails") or [])[i].get("rowValue", "")
                         if i < len(c.get("rowDetails") or []) else "", base_url) for c in cols]
                for i in range(height)]
        rows = [header] + body if cols else []

    table = rows_to_md(rows)
    if table:
        blocks.append(table)
    elif data.get("damPath") or data.get("columnDetails"):  # the table has rows we could not get
        blocks.append(TABLE_PLACEHOLDER.format(url=base_url))
    return [b for b in blocks if b]


def block_md(node, base_url, depth=0):
    """Convert block-level HTML to a list of markdown blocks."""
    if isinstance(node, Comment):
        return []
    if isinstance(node, NavigableString):
        text = re.sub(r"\s+", " ", strip_tags(str(node))).strip()
        return [text] if text else []
    if not isinstance(node, Tag):
        return []

    name = node.name

    if name in ("script", "style", "noscript", "form", "iframe", "svg", "button"):
        return []
    if re.fullmatch(r"h[1-6]", name):
        # A heading is already emphasized; bold inside it only adds stray ** marks.
        text = re.sub(r"(?<!\\)\*\*", "", inline_md(node, base_url)).strip()
        return [f"{'#' * int(name[1])} {text}"] if text else []
    if name == "p":
        text = inline_md(node, base_url).strip()
        return [text] if text else []
    if name in ("ul", "ol"):
        lines = []
        for idx, li in enumerate(node.find_all("li", recursive=False), start=1):
            marker = f"{idx}." if name == "ol" else "-"
            nested = [c for c in li.children if isinstance(c, Tag) and c.name in ("ul", "ol")]
            text = "".join(inline_md(c, base_url) for c in li.children if c not in nested).strip()
            if text:
                lines.append(f"{'  ' * depth}{marker} {text}")
            for sub in nested:
                lines.extend(block_md(sub, base_url, depth + 1))
        if depth == 0:
            return ["\n".join(lines)] if lines else []
        return lines
    if name == "blockquote":
        inner = "\n\n".join(b for c in node.children for b in block_md(c, base_url))
        return ["\n".join(f"> {line}" if line else ">" for line in inner.splitlines())]
    if name == "pre":
        return [f"```\n{node.get_text().strip()}\n```"]
    if name == "hr":
        return ["---"]
    if name == "img":
        img = inline_md(node, base_url)
        return [img] if img else []
    if name == "table":
        return html_table_md(node, base_url)
    if node.has_attr("data-table"):
        return data_table_md(node, base_url)
    if name == "a" and not is_inline(node):
        # A card wrapped in a link: keep its blocks and link the first one.
        blocks = [b for c in node.children for b in block_md(c, base_url, depth)]
        href = resolve_href(node, base_url)
        if blocks and href:
            m = re.match(r"(#+ )?(.*)", blocks[0], re.S)
            blocks[0] = f"{m.group(1) or ''}[{m.group(2).strip()}]({href})"
        return blocks

    # generic container (div, section, figure, etc.): consecutive inline children
    # (text, links, spans) form one paragraph so links directly inside a <div> keep their URL.
    blocks, run = [], []

    def flush():
        text = "".join(inline_md(c, base_url) for c in run).strip()
        if text:
            blocks.append(text)
        run.clear()

    for child in node.children:
        if is_inline(child):
            run.append(child)
        else:
            flush()
            blocks.extend(block_md(child, base_url, depth))
    flush()
    return blocks


def clean_emphasis(md):
    """Drop emphasis marks that cannot pair up: empty bold (****), and on any line with an odd
    number of ** (or of single *), all of those marks. Escaped \\* (literal asterisks) is kept."""
    out = []
    for line in md.split("\n"):
        line = re.sub(r"(?<!\\)\*\*\s*\*\*", lambda m: " " if m.group(0).strip("*") else "", line)
        if re.match(r"#{1,6} ", line):  # headings are already emphasized
            line = re.sub(r"(?<!\\)\*\*", "", line)
        line = fix_pairs(line, r"(?<!\\)\*\*", 2)
        line = fix_pairs(line, r"(?<![\\*])\*(?!\*)", 1)
        out.append(line)
    return "\n".join(out)


def fix_pairs(line, marker_re, width):
    """Pair the emphasis markers on a line in order; drop an unpaired marker and any pair that is
    not valid Markdown (space just inside a marker, or nothing between them)."""
    spots = [m.start() for m in re.finditer(marker_re, line)]
    drop = set()
    if len(spots) % 2:
        drop.update(spots)  # cannot tell which one is stray
    else:
        for start, end in zip(spots[::2], spots[1::2]):
            inner = line[start + width:end]
            if not inner.strip() or inner[0].isspace() or inner[-1].isspace():
                drop.update((start, end))
    for pos in sorted(drop, reverse=True):
        line = line[:pos] + line[pos + width:]
    return line


def html_to_markdown(node, base_url):
    blocks = block_md(node, base_url)
    md = "\n\n".join(b for b in blocks if b.strip())
    return clean_emphasis(re.sub(r"\n{3,}", "\n\n", md).strip())


def is_english(text):
    """Rough check that the text is English rather than Spanish, French or CJK."""
    if len(re.findall(r"[\u3040-\u9fff\uac00-\ud7af]", text)) > 20:
        return False
    other = len(re.findall(r"(?i)\b(el|la|los|las|para|del|que|su|con|les|des|et|pour|une|est|vous)\b", text))
    en = len(re.findall(r"(?i)\b(the|and|for|your|with)\b", text))
    return en >= other


# ---------------------------------------------------------------------------
# URLs
# ---------------------------------------------------------------------------
def normalize_url(url):
    """Absolute URL without its #fragment (query kept: it can identify the page)."""
    p = urlparse(url)
    return urlunparse((p.scheme.lower(), p.netloc.lower(), p.path or "/", p.params, p.query, ""))


def site_of(url):
    host = urlparse(url).netloc.lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def same_site(url, base):
    return site_of(url) == site_of(base)


def is_file_link(url):
    return bool(FILE_EXT_RE.search(urlparse(url).path))


def section_path(url):
    """The path an endpoint's section lives under: /a/b/page.html -> /a/b/page, /a/b/ -> /a/b."""
    path = urlparse(url).path
    path = re.sub(r"/(?:index|default)\.\w+$", "", path)
    path = re.sub(r"\.(?:html?|aspx?|php|jsp)$", "", path)
    return path.rstrip("/")


def in_section(url, section):
    path = urlparse(url).path.rstrip("/")
    path = re.sub(r"\.(?:html?|aspx?|php|jsp)$", "", path)
    return section == "" or path == section or path.startswith(section + "/")


def is_blocked_redirect(resp):
    """True when the request was redirected to a login, sign-in or browser-check page."""
    return bool(resp.history) and bool(BLOCKED_URL_RE.search(urlparse(resp.url).path + "?" +
                                                            urlparse(resp.url).query))


def redirect_chain(resp):
    hops = [f"{r.status_code} {r.url}" for r in resp.history]
    return " -> ".join(hops + [f"{resp.status_code} {resp.url}"])


# ---------------------------------------------------------------------------
# Main content
# ---------------------------------------------------------------------------
def words_of(value):
    """'topicPageNav__container elementor-nav-menu' -> {'topic', 'page', 'nav', 'container', ...}."""
    text = " ".join(value) if isinstance(value, list) else (value or "")
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return {w.lower() for w in re.split(r"[^A-Za-z]+", text) if w}


def is_link_dense(el):
    text = len(el.get_text(strip=True))
    links = sum(len(a.get_text(strip=True)) for a in el.find_all("a"))
    return text == 0 or links / text >= LINK_DENSITY


def is_chrome(el):
    if not isinstance(el, Tag) or el.name in PAGE_TAGS or (el.get("role") or "").lower() == "main":
        return False
    if el.name in CHROME_TAGS or (el.get("role") or "").lower() in CHROME_ROLES:
        return True
    if el.name in ("header", "footer"):
        # A header/footer inside an article (title, byline, date) is content.
        return el.find_parent("article") is None
    words = chrome_words(el)
    if CHROME_WORDS & words:
        return True
    return bool(MENU_WORDS & words or el.name == "aside") and is_link_dense(el)


def chrome_words(el):
    """Class/id words, without "header"/"footer" when they name part of a content component
    or the element is a heading (e.g. <h3 class="cmp-accordion__header">)."""
    words = words_of(el.get("class")) | words_of(el.get("id"))
    if re.fullmatch(r"h[1-6]", el.name) or COMPONENT_WORDS & words:
        words -= PAGE_PART_WORDS
    return words


def is_site_chrome(el):
    if not isinstance(el, Tag) or el.name in PAGE_TAGS:
        return False
    if el.name in ("header", "footer"):
        return el.find_parent("article") is None
    if (el.get("role") or "").lower() in SITE_CHROME_ROLES:
        return True
    return bool(SITE_CHROME_WORDS & chrome_words(el))


def is_menu(el):
    if el.name == "nav" or (el.get("role") or "").lower() in ("navigation", "menu", "menubar"):
        return True
    words = words_of(el.get("class")) | words_of(el.get("id"))
    return bool(MENU_WORDS & words or el.name == "aside") and is_link_dense(el)


def side_menu_links(soup, page_url, section):
    """Links in side (section) menus, i.e. menus outside the site header, footer and breadcrumb,
    that stay under the endpoint's section path. Call before content_root (which removes menus)."""
    links = []
    for menu in soup.find_all(is_menu):
        if is_site_chrome(menu) or menu.find_parent(is_site_chrome):
            continue
        for link in page_links(menu, page_url):
            if in_section(link, section) and link not in links:
                links.append(link)
    return links


def squash(text):
    return re.sub(r"\s+", " ", text).strip()


def is_toggle(el):
    """An accordion, collapsible or tab title: <summary>, an element that controls a panel
    (aria-controls), a tab, or a Bootstrap-style collapse/tab toggle."""
    if el.name == "summary" or (el.get("role") or "").lower() == "tab" or el.has_attr("aria-controls"):
        return True
    return (el.get("data-toggle") or el.get("data-bs-toggle") or "").lower() in ("collapse", "tab", "pill")


def toggle_panel(toggle, soup):
    """The panel a toggle opens, from aria-controls, data-(bs-)target or an #id href; None if unknown."""
    refs = (toggle.get("aria-controls") or "").split()
    refs += [toggle.get(k) or "" for k in ("data-target", "data-bs-target", "href")]
    for ref in refs:
        ref = ref.strip().lstrip("#")
        if ref and re.fullmatch(r"[\w:.-]+", ref):
            panel = soup.find(id=ref)
            if panel is not None and panel is not toggle and toggle not in panel.descendants:
                return panel
    return None


def expand_collapsibles(soup):
    """Keep the title of every accordion item, FAQ question and tab as a bold line placed right
    before its panel. Panels hidden until clicked are already in the HTML and are kept as is."""
    for toggle in soup.find_all(is_toggle):
        if toggle.decomposed or toggle.find_parent(is_chrome):
            continue
        title = squash(toggle.get_text(" "))
        if not title or TOGGLE_ALL_RE.match(title) or TOGGLE_WORD_RE.match(title):
            continue
        href = (toggle.get("href") or "").strip()
        if toggle.name == "a" and href and not href.startswith("#"):
            continue  # a real link, not a toggle
        panel = toggle_panel(toggle, soup)
        # Replace the whole title wrapper (e.g. <h3><button>Question</button></h3>), not just the button.
        wrapper = toggle
        while (wrapper.parent is not None and wrapper.parent.name not in PAGE_TAGS
               and squash(wrapper.parent.get_text(" ")) == title
               and (panel is None or wrapper.parent not in panel.parents)):
            wrapper = wrapper.parent
        bold = soup.new_tag("p")
        bold.append(soup.new_tag("strong"))
        bold.strong.string = title
        if panel is not None and not panel.decomposed:
            panel.insert_before(bold)  # tabs: titles sit in a tab list away from their panels
            wrapper.decompose()
        else:
            wrapper.replace_with(bold)


def placeholder(soup, page_url):
    p = soup.new_tag("p")
    p.string = CONTENT_PLACEHOLDER.format(url=page_url)
    return p


def is_hidden_embed(el):
    style = (el.get("style") or "").replace(" ", "").lower()
    return (str(el.get("width", "")).strip() in ("0", "1") or str(el.get("height", "")).strip() in ("0", "1")
            or "display:none" in style or "visibility:hidden" in style
            or (el.get("aria-hidden") or "").lower() == "true")


def mark_unextracted(root, soup, page_url):
    """Write [Content not extracted: see URL] where the page shows content that is not in its HTML:
    embedded frames and plugins, containers a script fills in, and images that carry information."""
    for el in root.find_all(OPAQUE_TAGS):
        if el.decomposed:
            continue
        if is_hidden_embed(el):
            el.decompose()
        else:
            el.replace_with(placeholder(soup, page_url))
    for el in root.find_all(True):
        if el.decomposed or el.name in PAGE_TAGS:
            continue
        text = el.get_text(" ", strip=True)
        words = words_of(el.get("class")) | words_of(el.get("id"))
        if text or el.find("img") is not None or "icon" in words or el.name == "i":
            empty_slot = False  # has content, or is an icon (e.g. <i class="icon--map">)
        elif el.name in ("div", "section", "figure"):
            empty_slot = bool(JS_SLOT_WORDS & words)
        else:
            empty_slot = bool(LOADER_WORDS & words)
        if empty_slot or (text and LOADING_TEXT_RE.match(text) and not el.find(True, recursive=False)):
            el.replace_with(placeholder(soup, page_url))
    for img in root.find_all("img"):
        words = (words_of(img.get("alt")) | words_of(img.get("title")) | words_of(img.get("class"))
                 | words_of(urlparse(img.get("src") or "").path))
        if INFO_IMAGE_WORDS & words:
            img.insert_after(placeholder(soup, page_url))


def content_root(soup, page_url):
    """The page's main content: <main>/[role=main] (else <body>) without menus, headers, footers,
    breadcrumbs, dialogs or cookie banners. A non-<nav> chrome element that holds the page's <h1>
    is kept (some page builders wrap the page title in a <footer>)."""
    for el in soup(["script", "style", "noscript", "template", "svg"]):
        el.decompose()
    # Visually hidden helper text (e.g. "Grid 1" table labels); inside a link it may be the link's text.
    for el in soup.find_all(class_=lambda c: bool(c and SR_ONLY_CLASS_RE.match(c))):
        if not el.decomposed and el.find_parent("a") is None:
            el.decompose()
    expand_collapsibles(soup)  # before buttons go: accordion titles are often <button>s
    for el in soup(["input", "select", "textarea", "button"]):
        el.decompose()
    candidates = [m for m in soup.select("main, [role=main]") if m.get_text(strip=True)]
    root = candidates[0] if candidates else (soup.body or soup)
    for el in list(root.find_all(True)):
        if el.decomposed or not is_chrome(el):
            continue
        if el.name != "nav" and el.find("h1") and not el.find_parent(is_chrome):
            continue
        el.decompose()
    # Expand all / Collapse all controls
    for el in root.find_all(True):
        if not el.decomposed and TOGGLE_ALL_RE.match(el.get_text(" ", strip=True) or "x"):
            el.decompose()
    mark_unextracted(root, soup, page_url)
    unwrap_layout_tables(root)
    # Links with no text and no image alt text (icon links) would be written without link text.
    for a in root.find_all("a"):
        if not a.get_text(strip=True) and not any(img.get("alt", "").strip() for img in a.find_all("img")):
            a.decompose()
    return root


def is_layout_table(table):
    """A table used for page layout rather than data: marked presentational, or holding
    headings, lists or other tables in its cells."""
    if (table.get("role") or "").lower() in ("presentation", "none"):
        return True
    rows = [tr for tr in table.find_all("tr") if tr.find_parent("table") is table]
    if max((len(tr.find_all(["td", "th"], recursive=False)) for tr in rows), default=0) <= 1:
        return True
    return table.find(["table", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol"]) is not None


def unwrap_layout_tables(root):
    """Layout tables become plain blocks so their content is not written as a Markdown table."""
    layout = [t for t in root.find_all("table") if is_layout_table(t)]
    for table in layout:
        for el in table.find_all(["thead", "tbody", "tfoot", "tr", "th", "td", "caption"]):
            if el.find_parent("table") is table:
                el.name = "div"
    for table in layout:
        table.name = "div"


def main_heading(root, soup):
    """The page's main heading: the <h1> of the main content, else an <h1> outside menus, headers,
    footers and search forms, else the page's own title (og:title / <title> without the site name)."""
    h1 = root.find(lambda t: t.name == "h1" and t.get_text(strip=True))
    if h1 is None:
        h1 = soup.find(lambda t: t.name == "h1" and t.get_text(strip=True)
                       and t.find_parent(is_chrome) is None and t.find_parent("form") is None)
    if h1 is not None:
        title = squash(h1.get_text(" "))
        # A heading split over two <h1>s ("VGIC Statement re:" + "New PG&E Dynamic Export Rate").
        nxt = h1.find_next(re.compile(r"^h[1-6]$"))
        if title.endswith(":") and nxt is not None and nxt.name == "h1" and nxt.get_text(strip=True):
            title = f"{title} {squash(nxt.get_text(' '))}"
        return title
    og = soup.find("meta", property="og:title")
    title = (og.get("content") if og else None) or (soup.title.get_text(" ") if soup.title else "")
    title = squash(title)
    site = soup.find("meta", property="og:site_name")
    site = squash(site.get("content") or "") if site else ""
    parts = re.split(r"\s+[|–—-]\s+", title)
    if len(parts) > 1 and (not site or squash(parts[-1]).lower() == site.lower() or len(parts[-1]) < len(parts[0])):
        title = " - ".join(parts[:-1]) if len(parts) > 2 else parts[0]
    return title or None


def decode_cf_emails(soup):
    """Cloudflare hides email addresses as "[email protected]" with the address hex-encoded
    (first byte is the XOR key). Put the real address back as text and as a mailto: link."""
    def decode(hexstr):
        try:
            key = int(hexstr[:2], 16)
            return "".join(chr(int(hexstr[i:i + 2], 16) ^ key) for i in range(2, len(hexstr), 2))
        except ValueError:
            return None

    for el in soup.find_all(attrs={"data-cfemail": True}):
        email = decode(el["data-cfemail"])
        if email:
            el.replace_with(email)
    for a in soup.find_all("a", href=True):
        p = urlparse(a["href"])
        if p.path.endswith(CF_EMAIL_PATH):
            email = decode(p.fragment) if p.fragment else None
            email = email or (a.get_text(strip=True) if "@" in a.get_text() else None)
            if email:
                a["href"] = f"mailto:{email}"
            else:
                a.unwrap()


def page_links(root, page_url):
    """Same-site HTML pages linked from inside root, in page order."""
    links = []
    for a in root.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            continue
        link = normalize_url(urljoin(page_url, href))
        if urlparse(link).scheme not in ("http", "https") or not same_site(link, page_url):
            continue
        if is_file_link(link) or link == page_url or link in links:
            continue
        links.append(link)
    return links


# ---------------------------------------------------------------------------
# Content-derived fields
# ---------------------------------------------------------------------------
def to_iso_date(text):
    """A full date (day, month and year) as YYYY-MM-DD; month-and-year only returns None."""
    text = re.sub(r"(\d)(st|nd|rd|th)", r"\1", re.sub(r"[.,]", " ", text))
    text = re.sub(r"\bSept\b", "Sep", re.sub(r"\s+", " ", text).strip())
    for fmt in ("%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    return None


DOC_SUBJECT = (r"(?:This|These)\s+(?:page|document|guide|guidelines|information|notice|policy|schedule|"
               r"bulletin|terms|rates?|program guide|requirements|rules|version)")
# Statements about the whole document (a label at the start of a line, or "This document is ...").
DOC_VALID_FROM_RES = [
    rf"(?im)^[-\s]*(?:Effective date|Effective|In effect (?:as of|from)|Valid from|Date effective)"
    rf"(?: as of| on| from)?[:\s]+({DATE_RE})",
    rf"(?i)\b{DOC_SUBJECT}\s+(?:is|are|becomes?|takes? effect|came into effect|comes? into effect|"
    rf"(?:is|are) (?:effective|in effect|valid))(?:\s+(?:as of|on|from|starting))?\s+({DATE_RE})",
]
DOC_VALID_TO_RES = [
    rf"(?im)^[-\s]*(?:Expiry date|Expiration date|Expires|Valid until|Valid through|In effect until)[:\s]+({DATE_RE})",
    rf"(?i)\b{DOC_SUBJECT}\s+(?:expires?(?: on| after| as of)?|(?:is|are) (?:valid|in effect) (?:until|through)|"
    rf"(?:is|are) no longer (?:valid|in effect)(?: after| as of| on)?|"
    rf"(?:is|will be) superseded (?:on|after|as of))\s+({DATE_RE})",
]
# Any effective / expiry date on the page, for checking that the document states only one.
ANY_VALID_FROM_RE = rf"(?i)\b(?:effective|in effect|valid from|applies (?:as of|from))\b[^.\n]{{0,40}}?({DATE_RE})"
ANY_VALID_TO_RE = (rf"(?i)\b(?:expires?|expiry|expiration|valid (?:until|through)|in effect until|"
                   rf"no longer (?:valid|in effect))\b[^.\n]{{0,40}}?({DATE_RE})")


def single_date(text, doc_patterns, any_pattern):
    """The date when the page states exactly one for the whole document; None if it gives none or several."""
    stated = {to_iso_date(m.group(1)) for p in doc_patterns for m in re.finditer(p, text)} - {None}
    mentioned = {to_iso_date(m.group(1)) for m in re.finditer(any_pattern, text)} - {None}
    if len(stated) == 1 and mentioned <= stated:
        return stated.pop()
    return None


def plain_text(md):
    """Markdown without link targets, emphasis marks or link brackets (for date matching)."""
    text = re.sub(r"\]\([^)]*\)", "]", md)
    return re.sub(r"\\?\*|\[|\]", "", text)


WEEKDAY_RE = r"(?:Mon|Tues?|Wed|Thu(?:rs)?|Fri|Sat|Sun)(?:day|nesday|urday|sday)?\.?"
# A press-release dateline: an optional place / event prefix of capitalised words, then the date,
# then the text, e.g. "Ottawa, ON – June 3, 2026 – ...", "May 22, 2024; San Ramon, CA – ...",
# "DISTRIBUTECH 2025, Dallas, TX; March 24, 2025 – ...", "Tues April 14, 2026: ...".
DATELINE_RE = re.compile(rf"^(?:[A-Z0-9][\w&.'+-]*[\s,;()]*){{0,6}}?(?:{WEEKDAY_RE},?\s+)?({DATE_RE})"
                         rf"\s*(?:[;:–—]|-\s|,\s*[A-Z])")
NOT_PUBLICATION_RE = re.compile(r"(?i)^(?:last\s+)?(?:updated|revised|modified|reviewed|effective|"
                                r"valid|expires?|deadline|closing|closes)\b")


def publication_date(raw_text, page_url=None):
    """The page's publication date: a 'Published' (or similar) label, a press-release dateline, or a
    date standing alone right at the top of an article (also as a link to the page itself).
    'Last updated' and similar dates don't count, nor do event date ranges or dated lists of other pages."""
    text = plain_text(raw_text)
    # The label starts a line and its date is on the same line (a title ending in "...Published"
    # followed by another item's date on the next line is not a label).
    m = re.search(rf"(?im)^[ \t]*(?:Published(?: on)?|Publication date|Date published|Posted(?: on)?|"
                  rf"Released(?: on)?|Release date)[ \t]*:?[ \t]+({DATE_RE})", text)
    if m:
        return to_iso_date(m.group(1))
    content_blocks = 0
    seen_subheading = False  # a lone date after a sub-heading dates that section, not the page
    previous = ""
    for block in raw_text.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        # A sub-heading right under the page title is the article's subtitle, not a new section.
        if re.match(r"#{2,6} ", block) and not previous.startswith("# "):
            seen_subheading = True
        previous = block
        if not block or block.startswith(("#", "|", ">", "!", "- ", "* ")) or re.match(r"\d+\.\s", block):
            continue  # headings, tables, quotes, images and lists are not where a page dates itself
        if re.fullmatch(r"(?:\[[^\]]*\]\([^)]*\)[\s|/·•]*)+", block):
            # A block of links only (e.g. a dated list of other articles) - unless it is the page's
            # own date linked to the page itself, as some blogs print it under the title.
            own = re.fullmatch(rf"\[\**({DATE_RE})\**\]\(([^)\s]+)\)", block)
            if (own and page_url and not seen_subheading
                    and normalize_url(own.group(2)).rstrip("/") == normalize_url(page_url).rstrip("/")):
                return to_iso_date(own.group(1))
            continue
        plain = squash(plain_text(block))
        content_blocks += 1
        if NOT_PUBLICATION_RE.match(plain):
            continue
        m = DATELINE_RE.match(plain)
        if m and len(plain) > m.end() + 10:
            after_plain = plain[m.end():].lstrip(" ;:–—-")
            raw_after = block[block.find(m.group(1)) + len(m.group(1)):] if m.group(1) in block else ""
            if re.match(DATE_RE, after_plain):
                continue  # a date range (e.g. an event's start and end), not a dateline
            entry = re.match(r"[\s*_:;,–—-]*\[[^\]]*\]\([^)]*\)", raw_after)
            if entry and len(squash(plain_text(raw_after[entry.end():]))) < 25:
                continue  # "May 27, 2026: [Another page]" - an entry in a dated list, not a dateline
            return to_iso_date(m.group(1))
        if content_blocks <= 2 and not seen_subheading and re.fullmatch(f"({DATE_RE})", plain):
            return to_iso_date(plain)  # a lone date at the top of an article
    return None


def find_dates(raw_text, page_url=None):
    """(PublishedAt, ValidFrom, ValidTo) from full dates written on the page.
    'Last updated' is a revision date, not a publication date, and program deadlines are not ValidTo.
    ValidFrom / ValidTo are set only when the page states one such date for the whole document."""
    text = plain_text(raw_text)
    published_at = publication_date(raw_text, page_url)
    valid_from = single_date(text, DOC_VALID_FROM_RES, ANY_VALID_FROM_RE)
    valid_to = single_date(text, DOC_VALID_TO_RES, ANY_VALID_TO_RE)
    return published_at, valid_from, valid_to


TIME_SENSITIVE_RE = re.compile(
    r"\bdeadlines?\b|\bclos(?:e|es|ed|ing)\b|\bclosing date\b|\bdue (?:date|by|on)\b|\bapply by\b|"
    r"\bno later than\b|\bsubmi(?:t|tted|ssions?) (?:by|before|until)\b|\bapplications? (?:are )?due\b|"
    r"\blimited[- ]time\b|\bwhile (?:funds|supplies) last\b|\boffer (?:ends|expires|valid)\b|"
    r"\b(?:ends|expires) (?:on )?" + DATE_RE + r"|\buntil " + DATE_RE + r"|\bopen (?:until|through)\b", re.I)


def is_time_sensitive(raw_text):
    return 1 if TIME_SENSITIVE_RE.search(raw_text) else 0


def page_language(soup, raw_text):
    lang = ((soup.html.get("lang") if soup.html else None) or "").strip().lower()
    if lang:
        return "en" if lang.startswith("en") else lang
    return "en" if is_english(raw_text) else "unknown"


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------
class NotHtml(Exception):
    pass


class BlockedRedirect(Exception):
    """The request was redirected to a login or browser-check page."""


def get_html(url):
    """GET a page, reading the body only when the server says it is HTML (files are never downloaded)."""
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True)
    if is_blocked_redirect(resp):
        resp.close()
        raise BlockedRedirect(f"Redirected to login/browser-check page: {redirect_chain(resp)}")
    resp.raise_for_status()
    ctype = resp.headers.get("Content-Type", "").lower()
    if "html" not in ctype:
        resp.close()
        raise NotHtml(f"not HTML ({ctype or 'no Content-Type'})")
    resp.content  # read the body now that it is known to be HTML
    return resp


def crawl_page(url, endpoint, section=None):
    """One HTML page -> (document or None, links to crawl). Links are the same-site pages linked from
    the main content plus, when section is given, side-menu links under that section path.
    Raises on fetch errors and blocked redirects."""
    resp = get_html(url)
    retrieved_at = datetime.now(timezone.utc).isoformat()
    final_url = normalize_url(resp.url)
    soup = BeautifulSoup(resp.content, "html.parser")

    canonical = soup.find("link", rel="canonical")
    canonical_url = final_url
    if canonical and canonical.get("href"):
        candidate = normalize_url(urljoin(final_url, canonical["href"]))
        if same_site(candidate, final_url):
            canonical_url = candidate

    decode_cf_emails(soup)
    menu_links = side_menu_links(soup, final_url, section) if section is not None else []
    root = content_root(soup, final_url)
    title = main_heading(root, soup)
    links = page_links(root, final_url)
    links += [l for l in menu_links if l not in links and l != final_url]
    raw_text = html_to_markdown(root, final_url)
    # One placeholder is enough where several unextracted parts sit next to each other.
    raw_text = re.sub(r"(\[(?:Content|Table) not extracted: see [^\]]+\])(?:\n\n\1)+", r"\1", raw_text)

    language = page_language(soup, raw_text)
    if language != "en" or not is_english(raw_text):
        print(f"  [skip] not English ({language}): {url}")
        return None, links

    # Tables that could not be read already have a placeholder at their spot.
    tables_in_source = sum(1 for t in root.select("table, [data-table]") if not t.find_parent("table"))
    tables_done = len(TABLE_SEP_RE.findall(raw_text)) + raw_text.count("[Table not extracted:")
    if tables_done < tables_in_source:
        print(f"  [tables] {tables_in_source - tables_done} of {tables_in_source} tables missing: {url}")

    published_at, valid_from, valid_to = find_dates(raw_text, canonical_url)
    now = datetime.now(timezone.utc).isoformat()
    doc = {
        "DocCode": str(uuid.uuid5(uuid.NAMESPACE_URL, canonical_url)),
        "EndpointId": endpoint["EndpointId"],
        "CanonicalUrl": canonical_url,
        "Title": title,
        "Publisher": endpoint["Organization"],
        "DocumentType": None,  # filled in later by the classification step
        "Language": "en",
        "IsTimeSensitive": is_time_sensitive(raw_text),
        "PublishedAt": published_at,
        "ValidFrom": valid_from,
        "ValidTo": valid_to,
        "ContentHash": hashlib.sha256(raw_text.encode("utf-8")).hexdigest(),
        "Etag": resp.headers.get("ETag"),
        "LastModifiedHttp": resp.headers.get("Last-Modified"),
        "RetrievedAt": retrieved_at,
        "CreatedAt": now,
        "UpdatedAt": now,
        "Version": 1,
        "SupersedesVersion": None,
        "Status": "active",
        "BlobStoragePath": None,
        "ClassificationConfidence": None,
        "Notes": None,
        "RawText": raw_text,
    }
    return doc, links


def crawl_endpoint(endpoint):
    """The endpoint's Url plus the HTML pages it links to directly: same-site links from its main
    content, and side-menu links under the endpoint's section path. Links on those pages are not
    followed. Returns (documents, endpoint status for SourceEndpoints)."""
    url = endpoint["Url"].strip()
    status = {"EndpointId": endpoint["EndpointId"], "LastFetchedAt": datetime.now(timezone.utc).isoformat(),
              "LastFetchIsSuccessful": 1, "LastFetchError": None}
    print(f"[endpoint {endpoint['EndpointId']}] {url}")
    try:
        seed, links = crawl_page(url, endpoint, section=section_path(url))
    except Exception as e:
        status["LastFetchIsSuccessful"] = 0
        status["LastFetchError"] = str(e)
        print(f"  [fail] {e}")
        return [], status

    docs = [seed] if seed else []
    seen = {normalize_url(url)} | {d["CanonicalUrl"] for d in docs}
    print(f"  {len(links)} linked pages")
    for link in links:
        if link in seen:
            continue
        seen.add(link)
        if BLOCKED_URL_RE.search(urlparse(link).path + "?" + urlparse(link).query):
            print(f"  [skip] login/browser-check page: {link}")
            continue
        time.sleep(CRAWL_DELAY)
        try:
            doc, _ = crawl_page(link, endpoint)  # links on linked pages are not followed
        except (NotHtml, BlockedRedirect) as e:
            print(f"  [skip] {e}: {link}")
            continue
        except Exception as e:
            print(f"  [fail] {link} -> {e}")
            continue
        if doc and doc["CanonicalUrl"] not in {d["CanonicalUrl"] for d in docs}:
            seen.add(doc["CanonicalUrl"])
            docs.append(doc)
            print(f"  [ok] {doc['Title']}: {link}")
    return docs, status


def read_endpoints(limit=None, start=0, local=False):
    """Active HTML crawl endpoints from dbo.SourceEndpoints, ordered by EndpointId. start/limit are for
    testing (rows start .. start+limit-1, 0-based); without limit every matching endpoint is returned."""
    load_dotenv(os.path.join(ROOT, ".env"))
    conn = get_database_connection(local=local)
    try:
        cur = conn.cursor()
        cur.execute("SELECT e.EndpointId, e.Url, s.Organization "
                    "FROM dbo.SourceEndpoints e JOIN dbo.Sources s ON s.SourceId = e.SourceId "
                    "WHERE e.IngestionMethod = 'crawl' AND e.ContentType = 'html' AND e.IsActive = 1 "
                    "ORDER BY e.EndpointId")
        rows = [{"EndpointId": r[0], "Url": r[1], "Organization": r[2]} for r in cur.fetchall()]
    finally:
        conn.close()
    return rows[start:start + limit] if limit else rows[start:]


# ---------------------------------------------------------------------------
# Output: one JSON and one MD file; entries with the same DocCode / EndpointId are replaced
# ---------------------------------------------------------------------------
def fmt(value):
    return "NULL" if value is None else str(value)


def document_md(doc):
    meta = "\n".join(f"{k}: {fmt(doc[k])}" for k in DOCUMENT_FIELDS)
    return (f"# {doc['Title'] or doc['CanonicalUrl']}\n\n"
            f"```yaml\n{meta}\n```\n\n"
            f"## RawText\n\n{doc['RawText'] or 'NULL'}\n")


def upsert(existing, new, key):
    """Replace entries of existing that share key with an entry of new; add the rest. Order is kept."""
    merged = {e[key]: e for e in existing}
    for entry in new:
        merged[entry[key]] = entry
    return list(merged.values())


def load_results(path=None):
    path = path or OUTPUT_JSON
    if os.path.exists(path) and os.path.getsize(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"documents": [], "endpoints": []}


def save_results(documents, endpoints, json_path=None, md_path=None, keep_existing=False):
    """Merge this run into the JSON file (by DocCode and EndpointId) and rewrite the MD file from it.
    keep_existing: only add new entries; documents and endpoints already in the file stay as they are."""
    json_path, md_path = json_path or OUTPUT_JSON, md_path or OUTPUT_MD
    data = load_results(json_path)
    previous = {d["DocCode"]: d for d in data["documents"]}
    if keep_existing:
        known_endpoints = {e["EndpointId"] for e in data["endpoints"]}
        skipped = [d["CanonicalUrl"] for d in documents if d["DocCode"] in previous]
        documents = [d for d in documents if d["DocCode"] not in previous]
        endpoints = [e for e in endpoints if e["EndpointId"] not in known_endpoints]
        for url in skipped:
            print(f"  [kept existing] {url}")
    for doc in documents:
        if doc["DocCode"] in previous:
            # Same page again: keep when it was created and the endpoint that first found it.
            for k in ("CreatedAt", "EndpointId", "Publisher"):
                doc[k] = previous[doc["DocCode"]][k]
    data["documents"] = upsert(data["documents"],
                               [{k: d[k] for k in DOCUMENT_FIELDS + ["RawText"]} for d in documents], "DocCode")
    data["endpoints"] = upsert(data["endpoints"], endpoints, "EndpointId")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    write_markdown(data, md_path)
    return data


def recheck_published(json_path=None, md_path=None):
    """Re-apply the PublishedAt rule to every stored document's RawText (no crawling).
    Only PublishedAt changes, and UpdatedAt for the documents whose PublishedAt changed."""
    json_path, md_path = json_path or OUTPUT_JSON, md_path or OUTPUT_MD
    data = load_results(json_path)
    now = datetime.now(timezone.utc).isoformat()
    changed = []
    for doc in data["documents"]:
        published_at = publication_date(doc["RawText"], doc["CanonicalUrl"])
        if published_at != doc["PublishedAt"]:
            changed.append((doc["Title"], doc["PublishedAt"], published_at))
            doc["PublishedAt"], doc["UpdatedAt"] = published_at, now
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    write_markdown(data, md_path)
    return changed


def write_markdown(data, md_path):
    rows = ["| " + " | ".join(ENDPOINT_FIELDS) + " |", "|" + " --- |" * len(ENDPOINT_FIELDS)]
    rows += ["| " + " | ".join(fmt(e[k]).replace("|", "\\|") for k in ENDPOINT_FIELDS) + " |"
             for e in data["endpoints"]]
    header = (f"# Endpoint crawl\n\n"
              f"{len(data['endpoints'])} endpoints, {len(data['documents'])} documents.\n\n"
              f"## Endpoints\n\n" + "\n".join(rows) + "\n")
    body = "".join(f"\n\n---\n\n{document_md(d)}" for d in data["documents"])
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(header + body)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Crawl the active HTML crawl endpoints in dbo.SourceEndpoints.")
    parser.add_argument("--start", type=int, default=0, help="first endpoint to crawl (0-based; for testing)")
    parser.add_argument("--limit", type=int, default=None,
                        help="number of endpoints to crawl (default: all; for testing)")
    add_local_db_argument(parser)
    parser.add_argument("--keep-existing", action="store_true",
                        help="append only: leave documents and endpoints already in the output unchanged")
    parser.add_argument("--recheck-published", action="store_true",
                        help="don't crawl: re-apply the PublishedAt rule to the documents already saved")
    args = parser.parse_args(argv)

    if args.recheck_published:
        changed = recheck_published()
        for title, old, new in changed:
            print(f"  PublishedAt {fmt(old)} -> {fmt(new)}: {title}")
        print(f"Re-checked PublishedAt: {len(changed)} documents changed")
        return

    documents, endpoints = [], []
    found = set()
    for endpoint in read_endpoints(limit=args.limit, start=args.start, local=args.local_db):
        docs, status = crawl_endpoint(endpoint)
        # A page linked from several endpoints stays under the first one (CSV order) that found it.
        for doc in docs:
            if doc["DocCode"] not in found:
                found.add(doc["DocCode"])
                documents.append(doc)
        endpoints.append(status)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    data = save_results(documents, endpoints, keep_existing=args.keep_existing)
    print(f"Crawled {len(documents)} documents and {len(endpoints)} endpoints in this run "
          f"({len(data['documents'])} documents in total) to {os.path.abspath(OUTPUT_JSON)} "
          f"and {os.path.abspath(OUTPUT_MD)}")


if __name__ == "__main__":
    main()
