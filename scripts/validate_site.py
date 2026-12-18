#!/usr/bin/env python3
"""Validate the static site contract used by CI."""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from decimal import ROUND_HALF_UP, Decimal
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

SITE_URL = "https://2brain.pro/"

# Every public page: path inside site/ -> canonical URL. The sitemap must list
# exactly these URLs, in this order, and llms.txt must mention each of them.
PAGES = {
    "index.html": SITE_URL,
    "ai-transformation/index.html": "https://2brain.pro/ai-transformation/",
    "ai-solutions/index.html": "https://2brain.pro/ai-solutions/",
    "ai-billing/index.html": "https://2brain.pro/ai-billing/",
}

# The picture messengers and social networks show for a shared link. Each page
# has its own, so a shared service link does not show the homepage cover.
OG_IMAGES = {
    "index.html": "https://2brain.pro/assets/images/og-cover.png",
    "ai-transformation/index.html": "https://2brain.pro/assets/images/og-ai-transformation.png",
    "ai-solutions/index.html": "https://2brain.pro/assets/images/og-ai-solutions.png",
    "ai-billing/index.html": "https://2brain.pro/assets/images/og-ai-billing.png",
}
OG_IMAGE_SIZE = (1200, 630)

# The nginx Content-Security-Policy allows exactly one inline script (by hash)
# and no inline styles. Anything else is silently blocked in the browser.
INLINE_BOOTSTRAP = "document.documentElement.classList.remove('no-js')"
JSON_LD_MARKER = '<script type="application/ld+json">'


class SiteParser(HTMLParser):
    """Collect the small set of HTML signals that must always be present."""

    def __init__(self) -> None:
        super().__init__()
        self.lang: str | None = None
        self.title = ""
        self.description = ""
        self.canonical: str | None = None
        self.canonical_count = 0
        self.meta: dict[str, str] = {}
        self.open_graph: dict[str, str] = {}
        self.twitter: dict[str, str] = {}
        self.h1_count = 0
        self._in_title = False
        self._title_parts: list[str] = []
        self.local_assets: list[str] = []
        self.inline_style_tags: list[str] = []
        self.style_blocks = 0
        self.inline_scripts: list[str] = []
        self._inline_script_parts: list[str] | None = None
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.nav_links: list[str] = []
        self._in_site_nav = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if "style" in attributes:
            self.inline_style_tags.append(tag)
        if attributes.get("id"):
            self.ids.add(attributes["id"] or "")
        if tag == "nav" and "site-nav" in (attributes.get("class") or "").split():
            self._in_site_nav = True
        if tag == "a" and self._in_site_nav and attributes.get("href"):
            self.nav_links.append(attributes["href"] or "")
        if tag == "html":
            self.lang = attributes.get("lang")
        elif tag == "title":
            self._in_title = True
        elif tag == "h1":
            self.h1_count += 1
        elif tag == "style":
            self.style_blocks += 1
        elif tag == "script":
            script_type = (attributes.get("type") or "").lower()
            if not attributes.get("src") and script_type != "application/ld+json":
                self._inline_script_parts = []
        elif tag == "meta" and attributes.get("name", "").lower() == "description":
            self.description = attributes.get("content", "") or ""
        elif tag == "meta":
            name = (attributes.get("name") or "").lower()
            property_name = (attributes.get("property") or "").lower()
            content = attributes.get("content") or ""
            if name:
                self.meta[name] = content
            if property_name.startswith("og:"):
                self.open_graph[property_name] = content
            if name.startswith("twitter:"):
                self.twitter[name] = content
        elif tag == "link" and "canonical" in (attributes.get("rel", "") or "").lower():
            self.canonical_count += 1
            self.canonical = attributes.get("href")

        for attribute in ("href", "src"):
            value = attributes.get(attribute)
            if value and not value.startswith("//") and not urlsplit(value).scheme:
                self.links.append(value)
                if not value.startswith("#"):
                    self.local_assets.append(value)

    def handle_endtag(self, tag: str) -> None:
        if tag == "nav":
            self._in_site_nav = False
        if tag == "title":
            self.title = " ".join("".join(self._title_parts).split())
            self._title_parts.clear()
            self._in_title = False
        elif tag == "script" and self._inline_script_parts is not None:
            self.inline_scripts.append("".join(self._inline_script_parts).strip())
            self._inline_script_parts = None

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
        if self._inline_script_parts is not None:
            self._inline_script_parts.append(data)


def resolve_local(site: Path, page: Path, reference: str) -> Path | None:
    """Map a local href/src to a file under site/, or None if it is missing."""

    path = urlsplit(reference).path
    if not path:
        return page
    base = site if path.startswith("/") else page.parent
    target = base / path.lstrip("/")
    if target.is_file():
        return target
    if (target / "index.html").is_file():
        return target / "index.html"
    return None


def png_size(path: Path) -> tuple[int, int] | None:
    """Width and height from a PNG header, or None if the file is not a PNG."""

    header = path.read_bytes()[:24]
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        return None
    return int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")


def visible_text(fragment: str) -> str:
    """Text a visitor reads in an HTML fragment: no tags, single spaces."""

    return " ".join(unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def json_ld_graph(html: str) -> list[dict]:
    blocks = [block.split("</script>", 1)[0].strip() for block in html.split(JSON_LD_MARKER)[1:]]
    structured = [json.loads(block) for block in blocks]
    return [item for data in structured for item in data.get("@graph", [])]


def check_page(site: Path, relative: str, canonical: str, errors: list[str]) -> tuple[SiteParser, str] | None:
    """Run the checks every public page must pass. Returns the parsed page."""

    page = site / relative
    if not page.is_file():
        errors.append(f"site/{relative} is missing")
        return None

    def fail(message: str) -> None:
        errors.append(message if relative == "index.html" else f"{relative}: {message}")

    html = page.read_text(encoding="utf-8")
    parser = SiteParser()
    parser.feed(html)

    if parser.lang != "ru":
        fail(f"expected <html lang=\"ru\">, got {parser.lang!r}")
    if not parser.title:
        fail("title is missing")
    if not parser.description:
        fail("meta description is missing")
    if parser.canonical != canonical:
        fail(f"canonical must be {canonical}, got {parser.canonical!r}")
    if parser.canonical_count != 1:
        fail(f"expected exactly one canonical link, got {parser.canonical_count}")
    if parser.h1_count != 1:
        fail(f"expected exactly one H1, got {parser.h1_count}")
    if parser.meta.get("robots") != "index,follow":
        fail(f"robots meta must be 'index,follow', got {parser.meta.get('robots')!r}")
    for reference in parser.local_assets:
        if resolve_local(site, page, reference) is None:
            fail(f"local asset is missing: {reference}")

    if parser.inline_style_tags:
        fail(f"inline style attributes are blocked by the CSP: {', '.join(sorted(set(parser.inline_style_tags)))}")
    if parser.style_blocks:
        fail("<style> blocks are blocked by the CSP; use a stylesheet file")
    for script in parser.inline_scripts:
        if script != INLINE_BOOTSTRAP:
            fail("inline script is not allowed by the CSP hash; move it to a file")

    og_image = OG_IMAGES[relative]
    image_file = site / urlsplit(og_image).path.lstrip("/")
    if not image_file.is_file():
        fail(f"share image is missing: {urlsplit(og_image).path}")
    elif png_size(image_file) != OG_IMAGE_SIZE:
        fail(f"share image must be a {OG_IMAGE_SIZE[0]}x{OG_IMAGE_SIZE[1]} PNG, got {png_size(image_file)}")
    for key in ("og:image:alt", "twitter:image:alt"):
        actual = parser.open_graph.get(key) if key.startswith("og:") else parser.meta.get(key)
        if not actual:
            fail(f"{key} is missing")

    required_meta = {
        "og:type": "website",
        "og:locale": "ru_RU",
        "og:site_name": "2BRAIN",
        "og:title": parser.title,
        "og:description": parser.description,
        "og:url": canonical,
        "og:image": og_image,
        "og:image:type": "image/png",
        "og:image:width": "1200",
        "og:image:height": "630",
        "twitter:card": "summary_large_image",
        "twitter:title": parser.title,
        "twitter:description": parser.description,
        "twitter:image": og_image,
    }
    for key, expected in required_meta.items():
        actual = parser.open_graph.get(key) if key.startswith("og:") else parser.meta.get(key)
        if actual != expected:
            fail(f"{key} must be {expected!r}, got {actual!r}")

    return parser, html


def check_homepage(parser: SiteParser, html: str, errors: list[str]) -> None:
    expected_title = "2BRAIN — ИИ-трансформация и продуктовая разработка"
    expected_description = "2BRAIN помогает компаниям находить перспективные ИИ-сценарии, запускать продукты и масштабировать работающие решения."
    if parser.title != expected_title:
        errors.append("title changed without an approved copy update")
    if parser.description != expected_description:
        errors.append("meta description changed without an approved copy update")

    if JSON_LD_MARKER not in html or '"@type": "Organization"' not in html:
        errors.append("Organization JSON-LD is missing")
        return
    try:
        graph = json_ld_graph(html)
        types = {item.get("@type") for item in graph}
        required_types = {"Organization", "Person", "WebSite", "WebPage", "Service", "ItemList"}
        missing_types = required_types - types
        if missing_types:
            errors.append(f"JSON-LD types are missing: {', '.join(sorted(missing_types))}")
        product_urls = {item.get("item", {}).get("url") for item in next((item for item in graph if item.get("@type") == "ItemList"), {}).get("itemListElement", [])}
        expected_product_urls = {"https://airis.you/", "https://rec.2brain.pro/", "https://astr.2brain.pro/", "https://tutor.2brain.pro/"}
        if product_urls != expected_product_urls:
            errors.append("JSON-LD product URLs do not match the crawlable product links")
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        errors.append(f"JSON-LD is invalid: {exc}")


def check_service_page(relative: str, canonical: str, html: str, errors: list[str]) -> None:
    try:
        graph = json_ld_graph(html)
    except (ValueError, TypeError) as exc:
        errors.append(f"{relative}: JSON-LD is invalid: {exc}")
        return
    types = {item.get("@type") for item in graph}
    missing_types = {"WebPage", "Service", "BreadcrumbList"} - types
    if missing_types:
        errors.append(f"{relative}: JSON-LD types are missing: {', '.join(sorted(missing_types))}")
    page_urls = {item.get("url") for item in graph if item.get("@type") in {"WebPage", "Service"}}
    if page_urls != {canonical}:
        errors.append(f"{relative}: JSON-LD WebPage and Service must point to {canonical}")


FAQ_ITEM = re.compile(
    r'<details id="([^"]+)"[^>]*>\s*<summary>\s*<h3>(.*?)</h3>.*?</summary>\s*<p>(.*?)</p>\s*</details>',
    re.S,
)


def check_faq(relative: str, canonical: str, html: str, errors: list[str], region: str | None = None) -> None:
    """Search engines read the answers from JSON-LD, visitors read them on the page.

    The two copies must be the same text, and every question needs its own
    address (an id), because llms.txt and shared links point at single answers.
    """

    block = html if region is None else region  # the homepage has other <details>, so it passes just its FAQ section
    shown = [(f"{canonical}#{ident}", visible_text(question), visible_text(answer)) for ident, question, answer in FAQ_ITEM.findall(block)]
    if not shown or len(shown) != block.count("<details"):
        errors.append(f"{relative}: every question must be <details id=...> with an <h3> question and a one-paragraph answer")
        return
    try:
        faq_page = next((item for item in json_ld_graph(html) if item.get("@type") == "FAQPage"), None)
    except (ValueError, TypeError):
        return  # already reported by check_service_page
    if faq_page is None:
        errors.append(f"{relative}: FAQPage JSON-LD is missing")
        return
    marked = [(item.get("url"), item.get("name"), (item.get("acceptedAnswer") or {}).get("text")) for item in faq_page.get("mainEntity", [])]
    if len(marked) != len(shown):
        errors.append(f"{relative}: FAQPage JSON-LD has {len(marked)} questions, the page shows {len(shown)}")
        return
    for (url, question, answer), in_markup in zip(shown, marked):
        if in_markup != (url, question, answer):
            errors.append(f"{relative}: FAQPage JSON-LD differs from the visible answer to {question!r}")


# Pages outside the sitemap: privacy policy and the 404 page. They only have to
# be safe under the CSP, have one H1 and not link to missing local files.
UTILITY_PAGES = ("privacy/index.html", "404.html")


def check_modified_dates(site: Path, parsed: dict[str, tuple[SiteParser, str]], errors: list[str]) -> None:
    """dateModified in a page's JSON-LD and lastmod in the sitemap tell crawlers the same date."""

    try:
        lastmod = {
            url.findtext("{*}loc"): url.findtext("{*}lastmod")
            for url in ET.parse(site / "sitemap.xml").getroot().findall("{*}url")
        }
    except (ET.ParseError, OSError):
        return  # reported by the sitemap check
    for relative, (_, html) in parsed.items():
        modified = {item.get("dateModified") for item in json_ld_graph(html) if item.get("@type") == "WebPage"}
        if modified != {lastmod.get(PAGES[relative])}:
            errors.append(f"{relative}: dateModified {sorted(map(str, modified))} must equal the sitemap lastmod {lastmod.get(PAGES[relative])!r}")


def check_utility_pages(site: Path, errors: list[str]) -> None:
    for relative in UTILITY_PAGES:
        page = site / relative
        if not page.is_file():
            errors.append(f"site/{relative} is missing")
            continue
        parser = SiteParser()
        parser.feed(page.read_text(encoding="utf-8"))
        if parser.lang != "ru":
            errors.append(f"{relative}: expected <html lang=\"ru\">, got {parser.lang!r}")
        if parser.h1_count != 1:
            errors.append(f"{relative}: expected exactly one H1, got {parser.h1_count}")
        if parser.inline_style_tags or parser.style_blocks:
            errors.append(f"{relative}: inline styles are blocked by the CSP")
        if any(script != INLINE_BOOTSTRAP for script in parser.inline_scripts):
            errors.append(f"{relative}: inline script is not allowed by the CSP hash")
        for reference in parser.local_assets:
            if resolve_local(site, page, reference) is None:
                errors.append(f"{relative}: local asset is missing: {reference}")


def check_navigation(parsed: dict[str, tuple[SiteParser, str]], errors: list[str]) -> None:
    """One menu on every page, and no link that points at a missing section."""

    paths = {urlsplit(canonical).path: relative for relative, canonical in PAGES.items()}

    def absolute(relative: str, reference: str) -> tuple[str, str]:
        parts = urlsplit(reference)
        own_path = urlsplit(PAGES[relative]).path
        return (parts.path or own_path, parts.fragment)

    menus = {relative: [absolute(relative, link) for link in parser.nav_links] for relative, (parser, _) in parsed.items()}
    for relative, menu in menus.items():
        for path in paths:
            if path != "/" and (path, "") not in menu:
                errors.append(f"{relative}: the main menu does not link to {path}")
    if "index.html" in menus:
        for relative, menu in menus.items():
            if menu != menus["index.html"]:
                errors.append(f"{relative}: the main menu differs from the homepage menu")

    for relative, (parser, _) in parsed.items():
        for reference in parser.links:
            path, fragment = absolute(relative, reference)
            target = paths.get(path)
            if fragment and target in parsed and fragment not in parsed[target][0].ids:
                errors.append(f"{relative}: link {reference} points at a section that does not exist")


def check_llms_anchors(llms_text: str, parsed: dict[str, tuple[SiteParser, str]], errors: list[str]) -> None:
    paths = {urlsplit(canonical).path: relative for relative, canonical in PAGES.items()}
    for path, fragment in re.findall(r"https://2brain\.pro(/[^\s)#]*)#([A-Za-z0-9_-]+)", llms_text):
        target = paths.get(path)
        if target not in parsed or fragment not in parsed[target][0].ids:
            errors.append(f"llms.txt links to a section that does not exist: {path}#{fragment}")


def money(value: Decimal, cents: bool = False) -> str:
    """Format rubles the way the page prints them: '130 000 ₽', or '112,62 ₽' with cents."""

    quantum = Decimal("0.01") if cents else Decimal(1)
    whole, _, fraction = f"{value.quantize(quantum, rounding=ROUND_HALF_UP)}".partition(".")
    groups = []
    while whole:
        groups.append(whole[-3:])
        whole = whole[:-3]
    return f"{' '.join(reversed(groups))}{',' + fraction if cents else ''} ₽"


def check_pricing(relative: str, html: str, errors: list[str]) -> None:
    """The page quotes one rate; the calculator reads it from data-rate. They must agree.

    Invoice total = supplier invoice in rubles x (1 + rate). The page prints the
    worked example for a 100 000 ₽ supplier invoice, repeats the rate in prose
    and shows calculator results for the default amount and exchange rate, so a
    rate change that misses any of those is caught here.
    """

    def fail(message: str) -> None:
        errors.append(f"{relative}: {message}")

    def attribute(pattern: str) -> str | None:
        match = re.search(pattern, html)
        return match.group(1) if match else None

    raw_rate = attribute(r'data-calc data-rate="([0-9]+(?:\.[0-9]+)?)"')
    if raw_rate is None:
        fail("calculator attribute data-rate is missing")
        return
    rate = Decimal(raw_rate)
    percent = f"{rate.normalize():f}".replace(".", ",")
    text = visible_text(html)

    for fragment in (
        f"добавляем {percent}%",
        f"{percent}% к счёту поставщика",
        f"{percent}% от счёта поставщика",
        f"Наша ставка, {percent}%",
        f"Счёт поставщика + {percent}%",
    ):
        if fragment not in text:
            fail(f"pricing copy does not match the rate, expected {fragment!r}")

    supplier = Decimal(100000)
    for amount in (supplier, supplier * rate / 100, supplier * (1 + rate / 100)):
        if f"<td>{money(amount)}</td>" not in html:
            fail(f"the worked example must show {money(amount)}")

    # The cost breakdown (fee, transfer, tax) is internal and must not return to the page.
    for fragment in ("÷", "Вознаграждение", "Комиссия за перевод"):
        if fragment in text:
            fail(f"internal cost breakdown is back on the page: {fragment!r}")

    # Numbers shown before the script runs: default amount and exchange rate from the inputs.
    amount_value = attribute(r'value="([^"]+)"[^>]*data-calc-amount')
    exchange_value = attribute(r'value="([^"]+)"[^>]*data-calc-rate')
    if amount_value is None or exchange_value is None:
        fail("calculator inputs are missing their default values")
        return
    dollars = Decimal(amount_value.replace(" ", ""))
    exchange = Decimal(exchange_value.replace(" ", "").replace(",", "."))
    supplier_rubles = (dollars * exchange).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    total = (dollars * exchange * (1 + rate / 100)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    shown = {
        "data-calc-supplier": money(supplier_rubles),
        "data-calc-fee": money(total - supplier_rubles),
        "data-calc-total": money(total),
        "data-calc-per-usd": money(exchange * (1 + rate / 100), cents=True),
    }
    for marker, expected in shown.items():
        if f"{marker}>{expected}<" not in html:
            fail(f"calculator default for {marker} must be {expected}")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    site = root / "site"
    errors: list[str] = []

    parsed: dict[str, tuple[SiteParser, str]] = {}
    for relative, canonical in PAGES.items():
        result = check_page(site, relative, canonical, errors)
        if result:
            parsed[relative] = result

    if "index.html" in parsed:
        check_homepage(*parsed["index.html"], errors)
    for relative, canonical in PAGES.items():
        if relative != "index.html" and relative in parsed:
            check_service_page(relative, canonical, parsed[relative][1], errors)
    if "ai-billing/index.html" in parsed:
        check_pricing("ai-billing/index.html", parsed["ai-billing/index.html"][1], errors)
        check_faq("ai-billing/index.html", PAGES["ai-billing/index.html"], parsed["ai-billing/index.html"][1], errors)
    # Every page except /ai-billing/ (checked above on the whole page) has its FAQ in <section id="faq">,
    # next to other <details> blocks, so only that section is compared with the FAQPage JSON-LD.
    for relative, (_, page_html) in parsed.items():
        if relative == "ai-billing/index.html":
            continue
        faq_section = re.search(r'<section[^>]*id="faq".*?</section>', page_html, re.S)
        if faq_section is None:
            errors.append(f"{relative}: the FAQ section (id=\"faq\") is missing")
        else:
            check_faq(relative, PAGES[relative], page_html, errors, faq_section.group(0))
    check_modified_dates(site, parsed, errors)
    check_navigation(parsed, errors)
    check_utility_pages(site, errors)

    # Every page other than the homepage must be reachable from the homepage.
    if "index.html" in parsed:
        homepage_links = {urlsplit(reference).path for reference in parsed["index.html"][0].local_assets}
        for relative, canonical in PAGES.items():
            if relative != "index.html" and urlsplit(canonical).path not in homepage_links:
                errors.append(f"homepage does not link to {urlsplit(canonical).path}")

    canonical_urls = list(PAGES.values())
    robots = site / "robots.txt"
    sitemap = site / "sitemap.xml"
    if not robots.is_file() or "Sitemap: https://2brain.pro/sitemap.xml" not in robots.read_text(encoding="utf-8"):
        errors.append("robots.txt is missing or does not reference the canonical sitemap")
    if not sitemap.is_file() or SITE_URL not in sitemap.read_text(encoding="utf-8"):
        errors.append("sitemap.xml is missing or does not contain the canonical homepage")
    elif sitemap.is_file():
        try:
            root_element = ET.parse(sitemap).getroot()
            locs = [element.text for element in root_element.iter() if element.tag.endswith("}loc")]
            if locs != canonical_urls:
                errors.append(f"sitemap.xml must list exactly the public pages: {', '.join(canonical_urls)}")
        except ET.ParseError as exc:
            errors.append(f"sitemap.xml is invalid XML: {exc}")

    llms = site / "llms.txt"
    llms_text = llms.read_text(encoding="utf-8") if llms.is_file() else ""
    if SITE_URL not in llms_text:
        errors.append("llms.txt is missing or does not reference the homepage")
    for canonical in canonical_urls[1:]:
        if canonical not in llms_text:
            errors.append(f"llms.txt does not reference {canonical}")
    check_llms_anchors(llms_text, parsed, errors)

    result = {"ok": not errors, "errors": errors}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if errors:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
