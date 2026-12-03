"""Serviço de coleta RSS/Atom e monitoramento de páginas web (programações e tecnologia)."""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any

import httpx

from .email_imap import strip_html


class _TitleAndTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_title = False
        self._skip = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = True
        elif t in {"script", "style", "noscript"}:
            self._skip = True
        elif t in {"p", "br", "div", "li", "h1", "h2", "h3"}:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
        elif t in {"script", "style", "noscript"}:
            self._skip = False

    def handle_data(self, data: str) -> None:
        txt = data.strip()
        if not txt:
            return
        if self._in_title:
            self.title_parts.append(txt)
        elif not self._skip:
            self.text_parts.append(txt + " ")

    def result(self) -> tuple[str, str]:
        title = " ".join(self.title_parts).strip()
        body = re.sub(r"\s+", " ", "".join(self.text_parts)).strip()
        return title, body


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].lower()


def _parse_feed_date(raw: str | None) -> str:
    if not raw:
        return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    raw = raw.strip()
    try:
        return dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).isoformat(timespec="seconds")
    except ValueError:
        pass
    try:
        parsed = parsedate_to_datetime(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.isoformat(timespec="seconds")
    except Exception:
        return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def parse_keywords(raw: str | list[str] | None) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(k).strip().lower() for k in raw if str(k).strip()]
    return [k.strip().lower() for k in str(raw).split(",") if k.strip()]


def match_keywords(text: str, keywords: list[str]) -> list[str]:
    low = (text or "").lower()
    return [kw for kw in keywords if kw in low]


def parse_rss_xml(
    xml_text: str,
    source_name: str,
    topic: str,
    keywords: list[str],
    limit: int = 12,
) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text.strip())
    items: list[dict[str, Any]] = []

    rss_items = [elem for elem in root.iter() if _local_tag(elem.tag) == "item"]
    atom_entries = [elem for elem in root.iter() if _local_tag(elem.tag) == "entry"]

    for elem in (rss_items or atom_entries)[:limit]:
        title = ""
        link = ""
        summary = ""
        pub_raw = ""

        for child in elem:
            t = _local_tag(child.tag)
            text_val = (child.text or "").strip()
            if t == "title" and not title:
                title = strip_html(text_val)
            elif t == "link":
                href = child.attrib.get("href", "").strip()
                rel = child.attrib.get("rel", "alternate").strip()
                if href and (not link or rel == "alternate"):
                    link = href
                elif text_val and not link:
                    link = text_val
            elif t in {"description", "summary", "content"} and not summary:
                summary = strip_html(text_val)[:360]
            elif t in {"pubdate", "published", "updated", "date"} and not pub_raw:
                pub_raw = text_val

        if not title:
            continue

        matched = match_keywords(f"{title} {summary}", keywords)
        fp_src = f"{source_name}|{link or title}"
        fingerprint = hashlib.sha256(fp_src.encode("utf-8")).hexdigest()[:24]

        items.append(
            {
                "title": title[:220],
                "url": link[:400] or "",
                "summary": summary or f"Publicado em {source_name}",
                "topic": topic,
                "published_at": _parse_feed_date(pub_raw),
                "matched_keywords": ", ".join(matched),
                "fingerprint": fingerprint,
            }
        )

    return items


async def fetch_rss_items(
    url: str,
    source_name: str,
    topic: str,
    keywords: list[str],
    client: httpx.AsyncClient | None = None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    headers = {"User-Agent": "MonitorPessoalBot/1.0 (+local-personal-agent)"}
    if client is not None:
        resp = await client.get(url, headers=headers, follow_redirects=True)
        resp.raise_for_status()
        xml_text = resp.text
    else:
        async with httpx.AsyncClient(timeout=15.0) as local_client:
            resp = await local_client.get(url, headers=headers, follow_redirects=True)
            resp.raise_for_status()
            xml_text = resp.text
    return parse_rss_xml(xml_text, source_name, topic, keywords, limit=limit)


async def check_web_watch(
    url: str,
    source_name: str,
    topic: str,
    keywords: list[str],
    previous_hash: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    headers = {"User-Agent": "MonitorPessoalBot/1.0 (+local-personal-agent)"}
    if client is not None:
        resp = await client.get(url, headers=headers, follow_redirects=True)
        resp.raise_for_status()
        html = resp.text
    else:
        async with httpx.AsyncClient(timeout=15.0) as local_client:
            resp = await local_client.get(url, headers=headers, follow_redirects=True)
            resp.raise_for_status()
            html = resp.text

    parser = _TitleAndTextParser()
    parser.feed(html)
    parser.close()
    page_title, clean_text = parser.result()

    content_hash = hashlib.sha256(clean_text.encode("utf-8")).hexdigest()
    changed = previous_hash is None or previous_hash != content_hash
    matched = match_keywords(f"{page_title} {clean_text}", keywords)

    items: list[dict[str, Any]] = []
    if changed:
        snippet = clean_text[:300]
        if matched:
            first_kw = matched[0]
            idx = clean_text.lower().find(first_kw)
            if idx >= 0:
                start = max(0, idx - 60)
                snippet = clean_text[start : start + 300]

        items.append(
            {
                "title": f"[{source_name}] {page_title or 'Atualização detectada'}"[:220],
                "url": url,
                "summary": snippet or "Conteúdo da página foi atualizado.",
                "topic": topic,
                "published_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "matched_keywords": ", ".join(matched),
                "fingerprint": hashlib.sha256(f"{url}|{content_hash}".encode("utf-8")).hexdigest()[:24],
            }
        )

    return {
        "new_hash": content_hash,
        "changed": changed,
        "items": items,
    }
