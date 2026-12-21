from __future__ import annotations

import hashlib
import html
import logging
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from io import BytesIO
from xml.etree import ElementTree
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote_plus

import requests
from dateutil import parser as date_parser

log = logging.getLogger(__name__)
HEADERS = {"User-Agent": "PersonalMarketIntelligence/1.0 (research dashboard)"}


def _id(url: str, title: str) -> str:
    raw = (url or title).encode("utf-8", errors="ignore")
    return hashlib.sha1(raw).hexdigest()[:12]


def _plain(value: Any) -> str:
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _date(value: Any) -> str:
    if not value:
        return ""
    try:
        if isinstance(value, datetime):
            dt = value
        else:
            dt = date_parser.parse(str(value))
        return dt.isoformat()
    except Exception:
        return str(value)


def _item(kind: str, title: str, url: str, publisher: str, published_at: str,
          text: str, source_type: str = "secondary", extra: dict | None = None) -> dict:
    item = {
        "id": _id(url, title), "kind": kind, "title": _plain(title),
        "url": url or "", "publisher": _plain(publisher) or "출처 미상",
        "published_at": _date(published_at), "text": _plain(text),
        "source_type": source_type,
    }
    if extra:
        item.update(extra)
    return item


def _rss_items(feed_url: str, kind: str, publisher: str, limit: int = 15) -> list[dict]:
    """Read RSS 2.0 or Atom feeds using the standard XML parser."""
    try:
        response = requests.get(feed_url, headers=HEADERS, timeout=25)
        response.raise_for_status()
        root = ET.fromstring(response.content)
        def local_name(tag: str) -> str:
            return tag.rsplit("}", 1)[-1].lower()
        def child_text(node, *names: str) -> str:
            wanted = {x.lower() for x in names}
            for child in list(node):
                if local_name(child.tag) in wanted:
                    return " ".join(child.itertext()).strip()
            return ""
        entries = [n for n in root.iter() if local_name(n.tag) in {"item", "entry"}]
        out = []
        for entry in entries[:limit]:
            title = _plain(child_text(entry, "title"))
            link = child_text(entry, "link")
            # Atom represents link as an href attribute rather than text.
            if not link:
                for child in list(entry):
                    if local_name(child.tag) == "link":
                        rel = child.attrib.get("rel", "alternate")
                        if rel == "alternate" or not link:
                            link = child.attrib.get("href", "")
                            if rel == "alternate":
                                break
            summary = _plain(child_text(entry, "description", "summary", "content"))
            published = child_text(entry, "pubdate", "published", "updated")
            pub = publisher
            for child in list(entry):
                if local_name(child.tag) == "source":
                    pub = _plain(" ".join(child.itertext())) or publisher
                elif local_name(child.tag) == "author":
                    pub = _plain(child_text(child, "name")) or pub
            if title and link:
                out.append(_item(kind, title, link, pub, published, summary,
                                 extra={"feed_publisher": publisher}))
        return out
    except Exception as exc:
        log.warning("RSS fetch failed: %s (%s)", feed_url, exc)
        return []


def collect_news(cfg: dict) -> list[dict]:
    news_cfg = cfg.get("news", {})
    queries = news_cfg.get("queries", [])
    per_query = int(news_cfg.get("max_items_per_query", 12))
    naver_id = os.getenv("NAVER_CLIENT_ID", "").strip()
    naver_secret = os.getenv("NAVER_CLIENT_SECRET", "").strip()
    results: list[dict] = []

    if naver_id and naver_secret:
        for query in queries:
            try:
                response = requests.get(
                    "https://openapi.naver.com/v1/search/news.json",
                    params={"query": query, "display": min(per_query, 100), "sort": "date"},
                    headers={"X-Naver-Client-Id": naver_id,
                             "X-Naver-Client-Secret": naver_secret, **HEADERS}, timeout=25)
                response.raise_for_status()
                for entry in response.json().get("items", []):
                    results.append(_item(
                        "news", entry.get("title"), entry.get("originallink") or entry.get("link"),
                        "NAVER 검색 / 원문", entry.get("pubDate"), entry.get("description", "")))
            except Exception as exc:
                log.warning("NAVER news error for %s: %s", query, exc)
    elif news_cfg.get("google_news_rss", True):
        for query in queries:
            rss_url = ("https://news.google.com/rss/search?q=" + quote_plus(query)
                       + "&hl=ko&gl=KR&ceid=KR:ko")
            results.extend(_rss_items(rss_url, "news", f"Google News: {query}", per_query))

    # De-duplicate by URL/title hash. Keep the newest duplicate.
    unique: dict[str, dict] = {}
    for row in results:
        unique[row["id"]] = row
    return sorted(unique.values(), key=lambda x: x.get("published_at", ""), reverse=True)


def _extract_dart_document(api_key: str, receipt_no: str, max_chars: int = 10000) -> str:
    """Download the official OpenDART ZIP for internal analysis only; return text, not the file."""
    try:
        response = requests.get(
            "https://opendart.fss.or.kr/api/document.xml",
            params={"crtfc_key": api_key, "rcept_no": receipt_no},
            headers=HEADERS, timeout=45, stream=True)
        response.raise_for_status()
        content_length = int(response.headers.get("Content-Length", "0") or 0)
        if content_length > 20 * 1024 * 1024:
            log.info("Skipping large DART archive (%s bytes)", content_length)
            return ""
        chunks, total = [], 0
        for chunk in response.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            total += len(chunk)
            if total > 20 * 1024 * 1024:
                log.info("Skipping DART archive over 20MB")
                return ""
            chunks.append(chunk)
        data = b"".join(chunks)
        # API errors may be XML/JSON rather than ZIP.
        if not data.startswith(b"PK"):
            log.info("OpenDART original-document API returned a non-ZIP payload")
            return ""
        texts = []
        with zipfile.ZipFile(BytesIO(data)) as archive:
            for name in archive.namelist():
                if not name.lower().endswith((".xml", ".txt", ".html", ".htm")):
                    continue
                raw = b""
                try:
                    raw = archive.read(name)
                    root = ElementTree.fromstring(raw)
                    texts.append(" ".join(t.strip() for t in root.itertext() if t and t.strip()))
                except Exception:
                    # Some DART XML documents contain non-standard HTML fragments.
                    texts.append(_plain(raw.decode("utf-8", errors="ignore")))
                if sum(len(x) for x in texts) >= max_chars:
                    break
        return _plain(" ".join(texts))[:max_chars]
    except Exception as exc:
        log.info("Could not extract OpenDART original document %s: %s", receipt_no, exc)
        return ""


def collect_dart(cfg: dict) -> list[dict]:
    api_key = os.getenv("DART_API_KEY", "").strip()
    if not api_key:
        log.info("DART_API_KEY is empty; skipping OpenDART")
        return []
    timezone = ZoneInfo(cfg.get("timezone", "Asia/Seoul"))
    today = datetime.now(timezone).date()
    start = (today - timedelta(days=3)).strftime("%Y%m%d")
    end = today.strftime("%Y%m%d")
    params = {
        "crtfc_key": api_key, "bgn_de": start, "end_de": end,
        "sort": "date", "sort_mth": "desc", "page_no": 1, "page_count": 100,
    }
    try:
        response = requests.get("https://opendart.fss.or.kr/api/list.json",
                                params=params, headers=HEADERS, timeout=30)
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") != "000":
            log.warning("OpenDART returned %s: %s", payload.get("status"), payload.get("message"))
            return []
        rows = []
        for entry in payload.get("list", []):
            report_no = entry.get("rcept_no", "")
            url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={report_no}" if report_no else "https://dart.fss.or.kr/"
            rows.append(_item(
                "filing", entry.get("report_nm"), url, entry.get("corp_name", "DART"),
                entry.get("rcept_dt", ""),
                f"회사: {entry.get('corp_name', '')}; 보고서: {entry.get('report_nm', '')}; "
                f"접수번호: {report_no}; 시장구분: {entry.get('corp_cls', '')}",
                source_type="primary", extra={"corp_code": entry.get("corp_code", ""),
                                             "receipt_no": report_no}))
        # Fetch a small number of relevant original filing documents, not every attachment.
        priority_terms = ("주요사항", "영업", "배당", "자기주식", "유상증자", "무상증자",
                          "합병", "분할", "소송", "공급계약", "실적", "잠정")
        selected = [x for x in rows if any(t in x["title"] for t in priority_terms)][:6]
        for row in selected:
            receipt_no = row.get("receipt_no", "")
            if receipt_no:
                detail = _extract_dart_document(api_key, receipt_no)
                if detail:
                    row["text"] = (row.get("text", "") + "\n원문 발췌: " + detail).strip()
                    row["document_extracted"] = True
        return rows
    except Exception as exc:
        log.exception("OpenDART collection failed: %s", exc)
        return []


def _extract_pdf_text(url: str, max_chars: int = 12000) -> str:
    """Extract text only from a directly accessible PDF URL; never bypass access controls."""
    try:
        from pypdf import PdfReader
        response = requests.get(url, headers=HEADERS, timeout=40, stream=True)
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").lower()
        content_length = int(response.headers.get("Content-Length", "0") or 0)
        if content_length > 20 * 1024 * 1024:
            return ""
        data = response.content
        if len(data) > 20 * 1024 * 1024:
            return ""
        if "pdf" not in content_type and not data[:5].startswith(b"%PDF-"):
            return ""
        reader = PdfReader(BytesIO(data))
        chunks = []
        for page in reader.pages[:12]:
            chunks.append(page.extract_text() or "")
            if sum(map(len, chunks)) >= max_chars:
                break
        return "\n".join(chunks)[:max_chars]
    except Exception as exc:
        log.info("PDF not extracted (%s): %s", url, exc)
        return ""


def collect_broker_reports(cfg: dict) -> list[dict]:
    reports_cfg = cfg.get("broker_reports", {})
    results: list[dict] = []
    for feed in reports_cfg.get("rss_feeds", []):
        name, url = feed.get("name", "증권사 리서치"), feed.get("url", "")
        if not url:
            continue
        for row in _rss_items(url, "broker_report", name, 20):
            # Download only directly accessible public PDFs. The site publishes metadata and summaries,
            # not the PDF or extracted full text.
            pdf_text = _extract_pdf_text(row["url"])
            row["text"] = (row.get("text", "") + "\n" + pdf_text).strip()[:14000]
            row["source_type"] = "research_document"
            results.append(row)
    return results
