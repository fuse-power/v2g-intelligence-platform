import requests
from bs4 import BeautifulSoup
import pdfplumber
import docx
import io
import sqlite3
import hashlib
import uuid
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
import time

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Student Research Project; contact: sandeeprandhawa843@gmail.com)"
}

DB_PATH = r"C:\Users\sande\Downloads\v2g-v2.sqlite3"


def crawl(url: str):
    """Fetch a URL and return (text, etag, last_modified). Shared by all sites."""
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    content_type = resp.headers.get("Content-Type", "").lower()
    etag = resp.headers.get("ETag")
    last_modified = resp.headers.get("Last-Modified")

    if "pdf" in content_type or url.lower().endswith(".pdf"):
        with pdfplumber.open(io.BytesIO(resp.content)) as pdf:
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        return text, etag, last_modified

    if "word" in content_type or url.lower().endswith(".docx"):
        doc = docx.Document(io.BytesIO(resp.content))
        text = "\n".join(p.text for p in doc.paragraphs)
        return text, etag, last_modified

    soup = BeautifulSoup(resp.content, "html.parser")
    text = soup.get_text(separator="\n", strip=True)
    return text, etag, last_modified


def save_document(conn, url: str, title: str, text: str, published_at: str,
                   source_id: str, jurisdiction_id: str, publisher: str,
                   content_type: str, is_time_sensitive: bool,
                   etag: str = None, last_modified_http: str = None,
                   language: str = "en"):
    """Save one article into documents + document_versions. Shared by all sites."""
    now = datetime.now(timezone.utc).isoformat()
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    cur = conn.cursor()

    cur.execute("SELECT doc_id FROM documents WHERE canonical_url = ?", (url,))
    row = cur.fetchone()

    if row is None:
        doc_id = str(uuid.uuid4())
        cur.execute(
            """
            INSERT INTO documents
                (doc_id, source_id, canonical_url, title, publisher,
                 jurisdiction_id, content_type, language, is_time_sensitive,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (doc_id, source_id, url, title, publisher,
             jurisdiction_id, content_type, language, int(is_time_sensitive), now, now),
        )
    else:
        doc_id = row[0]

    cur.execute(
        "SELECT version, content_hash FROM document_versions WHERE doc_id = ? ORDER BY version DESC LIMIT 1",
        (doc_id,),
    )
    latest = cur.fetchone()

    if latest is not None and latest[1] == content_hash:
        conn.commit()
        return

    new_version = 1 if latest is None else latest[0] + 1

    if latest is not None:
        cur.execute(
            """
            UPDATE document_versions
            SET valid_to = ?, status = 'superseded'
            WHERE doc_id = ? AND version = ?
            """,
            (now, doc_id, latest[0]),
        )

    cur.execute(
        """
        INSERT INTO document_versions
            (doc_id, version, supersedes_version, published_at, retrieved_at,
             valid_from, valid_to, content_hash, etag, last_modified_http,
             raw_text, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, 'active', ?)
        """,
        (doc_id, new_version, latest[0] if latest else None,
         published_at, now, now, content_hash, etag, last_modified_http, text, now),
    )

    cur.execute("UPDATE documents SET updated_at = ? WHERE doc_id = ?", (now, doc_id))
    conn.commit()


# ---------------------------------------------------------------------------
# SITE: v2gnews.com (WordPress)
# ---------------------------------------------------------------------------
def crawl_v2gnews():
    SITE_API = "https://v2gnews.com/wp-json/wp/v2/posts"
    SOURCE_ID = "NEWS-04"
    JURISDICTION_ID = "intl"
    PUBLISHER = "V2G News"
    CONTENT_TYPE = "news"

    def get_all_articles():
        articles = []
        page = 1
        while True:
            resp = requests.get(
                SITE_API,
                params={"per_page": 100, "page": page},
                headers=HEADERS,
                timeout=15,
            )
            if resp.status_code == 400:
                break
            resp.raise_for_status()
            posts = resp.json()
            if not posts:
                break
            for post in posts:
                articles.append({"url": post["link"], "published_at": post["date"]})
            page += 1
        return articles

    conn = sqlite3.connect(DB_PATH)
    articles = get_all_articles()
    print(f"Found {len(articles)} articles on v2gnews.com")

    for i, article in enumerate(articles, start=1):
        url = article["url"]
        try:
            text = crawl(url)
            title = url.rstrip("/").split("/")[-1].replace("-", " ").title()
            save_document(conn, url, title, text, article["published_at"],
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE)
            print(f"[{i}/{len(articles)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(articles)}] FAILED: {url} -> {e}")

    conn.close()

# cite pge
def crawl_pge():
    import xml.etree.ElementTree as ET

    SITEMAP_URL = "https://www.pge.com/en.sitemap.xml"
    SOURCE_ID = "CA-05"
    JURISDICTION_ID = "us-ca"
    PUBLISHER = "Pacific Gas and Electric Company"
    CONTENT_TYPE = "news"

    KEYWORDS = ["v2x", "v2g", "v2h", "v2m", "vehicle-to-grid", "vehicle-to-home",
                "vehicle-to-everything", "vehicle-grid", "bidirectional"]

    resp = requests.get(SITEMAP_URL, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    ns = {"ns": "http://www.sitemaps.org/schemas/sitemap/0.9"}

    all_urls = [el.text for el in root.findall(".//ns:loc", ns)]
    candidate_urls = [u for u in all_urls if any(k in u.lower() for k in KEYWORDS)]
    print(f"Found {len(candidate_urls)} candidate URLs out of {len(all_urls)} total")

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0

    for i, url in enumerate(candidate_urls, start=1):
        try:
            text = crawl(url)
            if not any(k in text.lower() for k in KEYWORDS):
                print(f"[{i}/{len(candidate_urls)}] Skipped (content not relevant): {url}")
                continue

            title = url.rstrip("/").split("/")[-1].replace(".html", "").replace("-", " ").title()
            published_at = datetime.now(timezone.utc).isoformat()
            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE)
            saved_count += 1
            print(f"[{i}/{len(candidate_urls)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(candidate_urls)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} relevant documents.")
    conn.close()

# task 53 website
def crawl_task53():
    import requests
    from bs4 import BeautifulSoup

    SOURCE_ID = "INT-01"
    JURISDICTION_ID = "intl"
    PUBLISHER = "International Energy Agency, HEV TCP"
    CONTENT_TYPE = "research"

    SEED_PAGES = [
        "https://evtcp.org/contact/",
        "https://evtcp.org/about-us/",
        "https://evtcp.org/tasks/",
        "https://evtcp.org/countries/",
        "https://evtcp.org/latest/",
        "https://evtcp.org/publications/",
    ]

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0
    visited = set()

    # Step 1: find extra links (PDFs, sub-pages) from the seed pages
    all_urls = list(SEED_PAGES)
    for seed_url in SEED_PAGES:
        try:
            resp = requests.get(seed_url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for a_tag in soup.find_all("a", href=True):
                href = a_tag["href"]
                full_url = requests.compat.urljoin(seed_url, href)
                if "evtcp.org" not in full_url:
                    continue
                if full_url.lower().endswith(".pdf") and full_url not in all_urls:
                    all_urls.append(full_url)
        except Exception as e:
            print(f"Could not scan links on {seed_url}: {e}")

    print(f"Found {len(all_urls)} total URLs to crawl (6 seed pages + {len(all_urls)-6} discovered PDFs)")

    # Step 2: crawl and save each one
    for i, url in enumerate(all_urls, start=1):
        if url in visited:
            continue
        visited.add(url)
        try:
            text = crawl(url)
            title = url.rstrip("/").split("/")[-1].replace(".pdf", "").replace("-", " ").title()
            published_at = datetime.now(timezone.utc).isoformat()
            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE)
            saved_count += 1
            print(f"[{i}/{len(all_urls)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(all_urls)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()

# 4th website
def crawl_cpuc():
    SEED_URL = "https://www.cpuc.ca.gov/vgi"
    SOURCE_ID = "CA-01"
    JURISDICTION_ID = "us-ca"
    PUBLISHER = "California Public Utilities Commission"
    CONTENT_TYPE = "regulatory"
    ALLOWED_DOMAIN = "cpuc.ca.gov"

    KEYWORDS = ["v2x", "v2g", "v2h", "v2m", "vehicle-to-grid", "vehicle-to-home",
                "vehicle-to-everything", "vehicle-grid", "bidirectional",
                "vgi", "vehicle grid integration"]

    def get_links(url):
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.content, "html.parser")
        links = []
        for a_tag in soup.find_all("a", href=True):
            full_url = requests.compat.urljoin(url, a_tag["href"])
            if ALLOWED_DOMAIN not in full_url:
                continue
            link_text = a_tag.get_text(strip=True)
            links.append((link_text, full_url))
        return links

    def is_relevant(text_or_url):
        t = text_or_url.lower()
        return any(k in t for k in KEYWORDS)

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0
    visited = set()

    # Step 1: get links from the seed hub page
    seed_links = get_links(SEED_URL)
    level1_urls = [SEED_URL]
    for link_text, url in seed_links:
        if url in level1_urls:
            continue
        if is_relevant(link_text) or is_relevant(url):
            level1_urls.append(url)

    print(f"Found {len(level1_urls)-1} relevant links on seed page")

    # Step 2: go one level deeper into relevant sub-pages (skip PDFs, already final)
    all_urls = list(level1_urls)
    for url in level1_urls[1:]:
        if url.lower().endswith(".pdf"):
            continue
        try:
            sub_links = get_links(url)
            for link_text, sub_url in sub_links:
                if sub_url in all_urls:
                    continue
                if is_relevant(link_text) or is_relevant(sub_url):
                    all_urls.append(sub_url)
        except Exception as e:
            print(f"Could not scan sub-links on {url}: {e}")

    print(f"Total URLs to crawl: {len(all_urls)}")

    # Step 3: crawl and save each one
    for i, url in enumerate(all_urls, start=1):
        if url in visited:
            continue
        visited.add(url)
        try:
            text, etag, last_modified = crawl(url)
            title = url.rstrip("/").split("/")[-1].replace(".pdf", "").replace("-", " ").title()
            published_at = datetime.now(timezone.utc).isoformat()
            is_time_sensitive = not url.lower().endswith(".pdf")  # pages=True, PDFs=False

            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                          is_time_sensitive, etag, last_modified)
            saved_count += 1
            print(f"[{i}/{len(all_urls)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(all_urls)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()

# 5th website
def crawl_nrcan():
    SITEMAP_URL = "https://www.canada.ca/en/natural-resources-canada.sitemap.xml"
    SOURCE_ID = "CAN-01"
    JURISDICTION_ID = "ca-federal"
    PUBLISHER = "Natural Resources Canada"
    CONTENT_TYPE = "news"

    KEYWORDS = ["v2x", "v2g", "v2h", "v2m", "vehicle-to-grid", "vehicle-to-home",
                "vehicle-to-everything", "vehicle-grid", "bidirectional",
                "vgi", "vehicle-grid-integration", "electric-vehicle",
                "ev-charg", "zero-emission-vehicle", "smart-grid"]

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0

    # Step 1: fetch and parse sitemap
    resp = requests.get(SITEMAP_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

    all_entries = []
    for url_tag in root.findall("sm:url", ns):
        loc = url_tag.find("sm:loc", ns)
        lastmod = url_tag.find("sm:lastmod", ns)
        if loc is not None:
            all_entries.append({
                "url": loc.text,
                "lastmod": lastmod.text if lastmod is not None else None
            })

    print(f"Total URLs in sitemap: {len(all_entries)}")

    # Step 2: filter by keyword in URL slug
    matched_entries = [
        e for e in all_entries
        if any(kw in e["url"].lower() for kw in KEYWORDS)
    ]
    print(f"Matched {len(matched_entries)} URLs after keyword filter")

    # Step 3: crawl and save each matched URL
    for i, entry in enumerate(matched_entries, start=1):
        url = entry["url"]
        lastmod = entry["lastmod"]
        try:
            text, etag, last_modified = crawl(url)

            title = url.rstrip("/").split("/")[-1].replace(".html", "").replace("-", " ").title()

            # use sitemap's lastmod as published_at fallback
            published_at = lastmod if lastmod else datetime.now(timezone.utc).isoformat()

            is_time_sensitive = True  # all NRCan news posts

            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                          is_time_sensitive, etag, last_modified)
            saved_count += 1
            print(f"[{i}/{len(matched_entries)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(matched_entries)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()

# next website 6th
def crawl_openadr():
    SEED_URL = "https://www.openadr.org/"
    SOURCE_ID = "STD-05"
    JURISDICTION_ID = "intl"
    PUBLISHER = "OpenADR Alliance"
    CONTENT_TYPE = "standard"
    ALLOWED_DOMAIN = "openadr.org"
    CRAWL_DELAY = 10  # seconds, per robots.txt

    KEYWORDS = ["v2x", "v2g", "v2h", "v2m", "vehicle-to-grid", "vehicle-to-home",
                "vehicle-to-everything", "vehicle-grid", "bidirectional",
                "vgi", "vehicle grid integration", "demand response",
                "distributed energy", "der"]

    DISALLOWED_PATHS = ["/administrator/", "/cache/", "/components/", "/images/",
                         "/includes/", "/installation/", "/language/", "/libraries/",
                         "/media/", "/modules/", "/plugins/", "/tmp/", "/xmlrpc/",
                         "/mcdatafiles/", "/admin/", "/usage/", "/stats/",
                         "/server-status/", "/manual/", "/mrtg/", "/error/",
                         "/icons/", "/cgi-bin/", "/certification/", "/configuration/",
                         "/core/", "/form/", "/invoice/", "/list/", "/membership/",
                         "/message/", "/message2/", "/search/", "/unsubscribe/",
                         "/mc/", "/services/", "/cp/"]

    def is_disallowed(url):
        return any(path in url for path in DISALLOWED_PATHS)

    def get_links(url):
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.content, "html.parser")
        links = []
        for a_tag in soup.find_all("a", href=True):
            full_url = requests.compat.urljoin(url, a_tag["href"])
            if ALLOWED_DOMAIN not in full_url:
                continue
            if is_disallowed(full_url):
                continue
            link_text = a_tag.get_text(strip=True)
            links.append((link_text, full_url))
        return links

    def is_relevant(text_or_url):
        t = text_or_url.lower()
        return any(k in t for k in KEYWORDS)

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0
    visited = set()

    # Step 1: get links from the homepage
    time.sleep(CRAWL_DELAY)
    seed_links = get_links(SEED_URL)
    level1_urls = [SEED_URL]
    for link_text, url in seed_links:
        if url in level1_urls:
            continue
        if is_relevant(link_text) or is_relevant(url):
            level1_urls.append(url)

    print(f"Found {len(level1_urls)-1} relevant links on homepage")

    # Step 2: go one level deeper into relevant sub-pages
    all_urls = list(level1_urls)
    for url in level1_urls[1:]:
        if url.lower().endswith(".pdf"):
            continue
        try:
            time.sleep(CRAWL_DELAY)
            sub_links = get_links(url)
            for link_text, sub_url in sub_links:
                if sub_url in all_urls:
                    continue
                if is_relevant(link_text) or is_relevant(sub_url):
                    all_urls.append(sub_url)
        except Exception as e:
            print(f"Could not scan sub-links on {url}: {e}")

    print(f"Total URLs to crawl: {len(all_urls)}")

    # Step 3: crawl and save each one
    for i, url in enumerate(all_urls, start=1):
        if url in visited:
            continue
        visited.add(url)
        try:
            time.sleep(CRAWL_DELAY)
            text, etag, last_modified = crawl(url)
            title = url.rstrip("/").split("/")[-1].replace(".html", "").replace("-", " ").title()
            published_at = datetime.now(timezone.utc).isoformat()
            is_time_sensitive = not url.lower().endswith(".pdf")

            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                          is_time_sensitive, etag, last_modified)
            saved_count += 1
            print(f"[{i}/{len(all_urls)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(all_urls)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()

# 7th website
def crawl_northx():
    import re

    API_URL = "https://northx.ca/wp-json/wp/v2/posts"
    SOURCE_ID = "BC-05"  
    JURISDICTION_ID = "ca-bc"
    PUBLISHER = "NorthX Climate Tech"
    CONTENT_TYPE = "news"

    KEYWORDS = ["v2x", "v2g", "v2h", "v2m", "vehicle-to-grid", "vehicle-to-home",
                "vehicle-to-everything", "vehicle grid", "bidirectional",
                "vgi", "vehicle grid integration", "electric vehicle",
                "ev charg", "smart grid", "demand response",
                "distributed energy", "battery storage"]

    def strip_html(html):
        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def is_relevant(title, content_text):
        combined = (title + " " + content_text).lower()
        return any(kw in combined for kw in KEYWORDS)

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0
    page = 1
    per_page = 50
    total_checked = 0

    while True:
        resp = requests.get(API_URL, headers=HEADERS,
                             params={"per_page": per_page, "page": page}, timeout=20)
        if resp.status_code == 400:  # no more pages
            break
        resp.raise_for_status()
        posts = resp.json()
        if not posts:
            break

        for post in posts:
            total_checked += 1
            title = post["title"]["rendered"]
            content_html = post["content"]["rendered"]
            content_text = strip_html(content_html)
            url = post["link"]
            published_at = post["date_gmt"]

            if not is_relevant(title, content_text):
                continue

            try:
                content_hash_input = content_text
                etag = None
                last_modified = post.get("modified_gmt")

                save_document(conn, url, strip_html(title), content_text, published_at,
                              SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                              True, etag, last_modified)
                saved_count += 1
                print(f"Saved: {url}")
            except Exception as e:
                print(f"FAILED: {url} -> {e}")

        page += 1
        time.sleep(1)  # be polite, though no crawl-delay specified for API

    print(f"Checked {total_checked} total posts, saved {saved_count} relevant documents.")
    conn.close()

# next website
def crawl_bcgov_ice():
    SEED_URL = "https://www2.gov.bc.ca/gov/content/industry/electricity-alternative-energy/innovative-clean-energy-solutions/innovative-clean-energy-ice-fund"
    SOURCE_ID = "BC-04"
    JURISDICTION_ID = "ca-bc"
    PUBLISHER = "Government of British Columbia - Innovative Clean Energy Fund"
    CONTENT_TYPE = "funding"
    CRAWL_DELAY = 2
    ALLOWED_PREFIX = "https://www2.gov.bc.ca/gov/content/industry/electricity-alternative-energy/innovative-clean-energy-solutions"

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0

    resp = requests.get(SEED_URL, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.content, "html.parser")

    # Collect the seed page plus any links that stay inside this program's section
    urls = [SEED_URL]
    for a_tag in soup.find_all("a", href=True):
        full_url = requests.compat.urljoin(SEED_URL, a_tag["href"])
        if full_url.startswith(ALLOWED_PREFIX) and full_url not in urls:
            urls.append(full_url)
    print(f"Found {len(urls)} pages in the ICE section")

    for i, url in enumerate(urls, start=1):
        try:
            time.sleep(CRAWL_DELAY)
            text, etag, last_modified = crawl(url)
            if not text:
                continue
            title = url.rstrip("/").split("/")[-1].replace("-", " ").title()
            published_at = last_modified if last_modified else datetime.now(timezone.utc).isoformat()
            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                          True, etag, last_modified)
            saved_count += 1
            print(f"[{i}/{len(urls)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(urls)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()

# 8 website 
def crawl_bcgov_energy_ministry():
    SEED_URL = "https://www2.gov.bc.ca/gov/content/governments/organizational-structure/ministries-organizations/ministries/energy"
    SOURCE_ID = "BC-08"
    JURISDICTION_ID = "ca-bc"
    PUBLISHER = "Government of British Columbia - Ministry of Energy and Climate Solutions"
    CONTENT_TYPE = "policy"
    CRAWL_DELAY = 2

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0

    urls = [SEED_URL]

    for i, url in enumerate(urls, start=1):
        try:
            time.sleep(CRAWL_DELAY)
            text, etag, last_modified = crawl(url)
            if not text:
                continue
            title = "Ministry of Energy and Climate Solutions"
            published_at = last_modified if last_modified else datetime.now(timezone.utc).isoformat()
            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                          True, etag, last_modified)
            saved_count += 1
            print(f"[{i}/{len(urls)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(urls)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()

# next webiste
def crawl_charin():
    SEED_URL = "https://www.charin.global/technology/iso15118/"
    SOURCE_ID = "STD-02"
    JURISDICTION_ID = "intl"
    PUBLISHER = "CharIN e.V."
    CONTENT_TYPE = "standard"

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0

    try:
        text, etag, last_modified = crawl(SEED_URL)
        title = "ISO 15118"
        published_at = last_modified if last_modified else datetime.now(timezone.utc).isoformat()
        save_document(conn, SEED_URL, title, text, published_at,
                      SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                      True, etag, last_modified)
        saved_count += 1
        print(f"Saved: {SEED_URL}")
    except Exception as e:
        print(f"FAILED: {SEED_URL} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()

# next one
def crawl_ocpp():
    SITEMAPS = [
        "https://openchargealliance.org/post-sitemap.xml",
        "https://openchargealliance.org/protocol-sitemap.xml",
        "https://openchargealliance.org/whitepaper-sitemap.xml",
    ]
    SOURCE_ID = "STD-03"
    JURISDICTION_ID = "intl"
    PUBLISHER = "Open Charge Alliance"
    CONTENT_TYPE = "standard"
    CRAWL_DELAY = 2

    KEYWORDS = ["v2g", "v2x", "v2h", "bidirectional", "vehicle-to-grid",
                "vehicle to grid", "smart-charging", "smart charging",
                "plug-and-charge", "plug-charge", "discharg"]

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

    all_urls = []
    for sm in SITEMAPS:
        resp = requests.get(sm, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        all_urls += [loc.text for loc in root.findall(".//sm:loc", ns) if loc.text]

    matched = [u for u in all_urls if any(kw in u.lower() for kw in KEYWORDS)]
    print(f"Total URLs: {len(all_urls)}, matched: {len(matched)}")

    for i, url in enumerate(matched, start=1):
        try:
            time.sleep(CRAWL_DELAY)
            text, etag, last_modified = crawl(url)
            if not text:
                continue
            title = url.rstrip("/").split("/")[-1].replace("-", " ").title()
            published_at = last_modified if last_modified else datetime.now(timezone.utc).isoformat()
            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                          True, etag, last_modified)
            saved_count += 1
            print(f"[{i}/{len(matched)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(matched)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()


# next website
def crawl_csa():
    SITEMAPS = [
        "https://www.csagroup.org/article-sitemap.xml",
        "https://www.csagroup.org/news_or_press-sitemap.xml",
        "https://www.csagroup.org/page-sitemap.xml",
        "https://www.csagroup.org/page-sitemap2.xml",
    ]
    SOURCE_ID = "CAN-05"
    JURISDICTION_ID = "ca-federal"
    PUBLISHER = "CSA Group"
    CONTENT_TYPE = "standard"
    CRAWL_DELAY = 10  # per robots.txt

    KEYWORDS = ["v2g", "v2x", "v2h", "bidirectional", "vehicle-to-grid",
                "electric-vehicle", "ev-charg", "charging", "zero-emission",
                "grid-interactive", "smart-grid", "energy-storage"]

    DISALLOWED_PATHS = ["/documents/codes-and-standards/publications/",
                        "/documents/resources-insights/", "/tag", "/category",
                        "/archive", "/feed/", "/wp-admin"]

    LANG_PATHS = ["/fr/", "/de/", "/nl/", "/zh-hans/", "/zh-hant/", "/ja/", "/ko/"]

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

    all_entries = []
    for sm in SITEMAPS:
        resp = requests.get(sm, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        for url_tag in root.findall("sm:url", ns):
            loc = url_tag.find("sm:loc", ns)
            lastmod = url_tag.find("sm:lastmod", ns)
            if loc is not None and loc.text:
                all_entries.append({"url": loc.text,
                                    "lastmod": lastmod.text if lastmod is not None else None})
        time.sleep(CRAWL_DELAY)

    matched = [e for e in all_entries
               if any(kw in e["url"].lower() for kw in KEYWORDS)
               and not any(p in e["url"] for p in DISALLOWED_PATHS)
               and not any(p in e["url"] for p in LANG_PATHS)]
    print(f"Total URLs: {len(all_entries)}, matched: {len(matched)}")

    for i, entry in enumerate(matched, start=1):
        url = entry["url"]
        try:
            time.sleep(CRAWL_DELAY)
            text, etag, last_modified = crawl(url)
            if not text:
                continue
            title = url.rstrip("/").split("/")[-1].replace("-", " ").title()
            published_at = entry["lastmod"] or last_modified or datetime.now(timezone.utc).isoformat()
            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                          True, etag, last_modified)
            saved_count += 1
            print(f"[{i}/{len(matched)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(matched)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()


# next website
def crawl_dunsky():
    SITEMAPS = [
        "https://dunsky.com/insight-sitemap.xml",
        "https://dunsky.com/project-sitemap.xml",
        "https://dunsky.com/post-sitemap.xml",
    ]
    SOURCE_ID = "CAN-06"
    JURISDICTION_ID = "ca-federal"
    PUBLISHER = "Dunsky Energy + Climate Advisors"
    CONTENT_TYPE = "research"
    CRAWL_DELAY = 2

    KEYWORDS = ["v2g", "v2x", "v2h", "bidirectional", "vehicle-to-grid",
                "electric-vehicle", "ev-", "charging", "electrification",
                "zero-emission", "demand-flexibility", "flexibility",
                "demand-response", "managed-charging", "fleet"]

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

    all_entries = []
    for sm in SITEMAPS:
        resp = requests.get(sm, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        for url_tag in root.findall("sm:url", ns):
            loc = url_tag.find("sm:loc", ns)
            lastmod = url_tag.find("sm:lastmod", ns)
            if loc is not None and loc.text:
                all_entries.append({"url": loc.text.split("#")[0],
                                    "lastmod": lastmod.text if lastmod is not None else None})

    matched = [e for e in all_entries if any(kw in e["url"].lower() for kw in KEYWORDS)]
    matched = list({e["url"]: e for e in matched}.values())  # remove duplicates
    print(f"Total URLs: {len(all_entries)}, matched: {len(matched)}")

    for i, entry in enumerate(matched, start=1):
        url = entry["url"]
        try:
            time.sleep(CRAWL_DELAY)
            text, etag, last_modified = crawl(url)
            if not text:
                continue
            title = url.rstrip("/").split("/")[-1].replace("-", " ").title()
            published_at = entry["lastmod"] or last_modified or datetime.now(timezone.utc).isoformat()
            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                          True, etag, last_modified)
            saved_count += 1
            print(f"[{i}/{len(matched)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(matched)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()

# next website
def crawl_electricity_canada():
    BASE_URL = "https://www.electricity.ca"
    NEWS_URL = "https://www.electricity.ca/news/"
    SOURCE_ID = "CAN-07"
    JURISDICTION_ID = "ca-federal"
    PUBLISHER = "Electricity Canada"
    CONTENT_TYPE = "news"
    CRAWL_DELAY = 2
    MAX_PAGES = 20  

    KEYWORDS = ["v2g", "v2x", "v2h", "bidirectional", "vehicle-to-grid",
                "electric-vehicle", "electric vehicle", "ev-", "charging",
                "electrification", "zero-emission", "smart-grid", "smart grid"]

    DISALLOWED_PATHS = ["/cpresources/", "/vendor/", "/.env"]

    def get_language(url):
        return "fr" if "/fr/" in url.lower() else "en"

    def get_links(url):
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.content, "html.parser")
        links = []
        for a_tag in soup.find_all("a", href=True):
            full_url = requests.compat.urljoin(url, a_tag["href"]).split("#")[0]
            if "electricity.ca/news/" not in full_url:
                continue
            if any(p in full_url for p in DISALLOWED_PATHS):
                continue
            links.append((a_tag.get_text(strip=True), full_url))
        return links

    def is_relevant(text):
        return any(k in text.lower() for k in KEYWORDS)

    conn = sqlite3.connect(DB_PATH)
    saved_count = 0
    article_urls = set()

    # Step 1: scan news listing pages (page 1, then /news/p2, /news/p3...)
    for page in range(1, MAX_PAGES + 1):
        listing_url = NEWS_URL if page == 1 else f"{NEWS_URL}p{page}"
        try:
            time.sleep(CRAWL_DELAY)
            links = get_links(listing_url)
        except Exception as e:
            print(f"Stopped at listing page {page}: {e}")
            break
        before = len(article_urls)
        for link_text, url in links:
            if url.rstrip("/") == NEWS_URL.rstrip("/"):
                continue
            if is_relevant(link_text) or is_relevant(url):
                article_urls.add(url)
        print(f"Listing page {page}: {len(article_urls) - before} new relevant links")

    article_urls = list(article_urls)
    print(f"Total URLs to crawl: {len(article_urls)}")

    # Step 2: crawl and save each article
    for i, url in enumerate(article_urls, start=1):
        try:
            time.sleep(CRAWL_DELAY)
            text, etag, last_modified = crawl(url)
            if not text:
                continue
            title = url.rstrip("/").split("/")[-1].replace("-", " ").title()
            published_at = last_modified or datetime.now(timezone.utc).isoformat()
            save_document(conn, url, title, text, published_at,
                          SOURCE_ID, JURISDICTION_ID, PUBLISHER, CONTENT_TYPE,
                          True, etag, last_modified, language=get_language(url))
            saved_count += 1
            print(f"[{i}/{len(article_urls)}] Saved: {url}")
        except Exception as e:
            print(f"[{i}/{len(article_urls)}] FAILED: {url} -> {e}")

    print(f"Done. Saved {saved_count} documents.")
    conn.close()
# ---------------------------------------------------------------------------
# Only runs whichever function is uncommented below
# ---------------------------------------------------------------------------
if __name__ == "__main__":
     #V2G News
    # crawl_v2gnews() 

    #  Pacific Gas and Electric Company 
    #crawl_pge()

    # Hybrid and Electric Vehicle Technology Collaboration Programme, International Energy Agency
     # crawl_task53()

     #California Public Utilities Commission
     # crawl_cpuc()

     #Natural Resources Canada
     # crawl_nrcan()

     #OpenADR Alliance
     # crawl_openadr()

     #NorthX Climate Tech
     #crawl_northx()

     #BC gov ICE Fund
     #crawl_bcgov_ice()

     #BC gov Energy Ministry
     #crawl_bcgov_energy_ministry()

     # CharIN
     #crawl_charin()

     #Open Charge Alliance
     #crawl_ocpp()

     # csa group
    #  crawl_csa()
     #crawl_dunsky()

     crawl_electricity_canada()
    

