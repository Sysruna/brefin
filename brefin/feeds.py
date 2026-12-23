"""Minimal stdlib RSS/Atom parser with explicit XXE/entity rejection."""

from __future__ import annotations

import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass

_UNSAFE_XML_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


@dataclass(frozen=True)
class FeedEntry:
    title: str
    url: str
    summary: str
    dedup_key: str


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_feed_xml(xml_text: str, max_items: int = 50) -> list[FeedEntry]:
    """Parse RSS 2.0 or Atom XML safely; rejects DTD/ENTITY declarations."""
    if not xml_text or not xml_text.strip():
        return []
    if _UNSAFE_XML_RE.search(xml_text):
        raise ValueError("Unsafe XML rejected (DOCTYPE/ENTITY not allowed)")
    root = ET.fromstring(xml_text)
    entries: list[FeedEntry] = []

    root_name = _local_tag(root.tag)
    if root_name == "rss" or root_name == "rdf":
        for item in root.iter():
            if _local_tag(item.tag) != "item":
                continue
            title = link = desc = guid = ""
            for child in item:
                tag = _local_tag(child.tag)
                text = (child.text or "").strip()
                if tag == "title":
                    title = text
                elif tag == "link":
                    link = text
                elif tag == "description":
                    desc = text
                elif tag == "guid":
                    guid = text
            if title or link:
                entries.append(
                    FeedEntry(
                        title=title or link,
                        url=link,
                        summary=desc[:1000],
                        dedup_key=guid or link or title,
                    )
                )
            if len(entries) >= max_items:
                break
    elif root_name == "feed":
        for entry in root:
            if _local_tag(entry.tag) != "entry":
                continue
            title = link = summary = eid = ""
            for child in entry:
                tag = _local_tag(child.tag)
                text = (child.text or "").strip()
                if tag == "title":
                    title = text
                elif tag == "link" and not link:
                    link = (child.attrib.get("href") or text).strip()
                elif tag in {"summary", "content"} and not summary:
                    summary = text
                elif tag == "id":
                    eid = text
            if title or link:
                entries.append(
                    FeedEntry(
                        title=title or link,
                        url=link,
                        summary=summary[:1000],
                        dedup_key=eid or link or title,
                    )
                )
            if len(entries) >= max_items:
                break
    else:
        raise ValueError(f"Unsupported feed format: {root_name}")

    return entries


def fetch_feed_xml(url: str, timeout: int = 10) -> str:
    if not url.startswith(("https://", "http://")):
        raise ValueError("Feed URL must use http:// or https://")
    req = urllib.request.Request(url, headers={"User-Agent": "brefin/0.1 (+https://www.sysruna.com)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(2_000_000).decode("utf-8", "ignore")
