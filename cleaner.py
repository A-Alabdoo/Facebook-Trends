"""Clean and normalize extracted Facebook posts before analysis."""

import re
import unicodedata
from typing import Iterable, List


def strip_emojis(text: str) -> str:
    """Remove emoji and other pictographic symbols from the text."""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text)
    return re.sub(
        "[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]",
        "",
        normalized,
        flags=re.UNICODE,
    )


def strip_links_and_hashtags(text: str) -> str:
    """Remove URLs and hashtags from post content."""
    if not text:
        return ""
    text = re.sub(r"https?://\S+|www\.\S+", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"#\w+", " ", text, flags=re.UNICODE)
    text = re.sub(r"@\w+", " ", text, flags=re.UNICODE)
    return text


def normalize_text(text: str) -> str:
    """Collapse whitespace and remove noisy punctuation left after cleanup."""
    if not text:
        return ""
    value = text.replace("\u200b", " ")
    value = re.sub(r"\s+", " ", value)
    value = re.sub(r"\s*([\.\-:;،،!?])\s*", r"\1 ", value)
    return value.strip(" \t\r\n\u00A0")


def is_meaningless_post_text(text: str) -> bool:
    """True when the text is empty or only a generic photo gallery label."""
    if not text:
        return True

    cleaned = normalize_text(text)
    if not cleaned:
        return True

    generic_patterns = [
        r"^Photos from .*?['’]s post$",
        r"^Photos from .*?$",
        r"^Image from .*?$",
        r"^See less$",
        r"^See more$",
        r"^.*?\b(post|story)\b.*?$",
    ]
    for pattern in generic_patterns:
        if re.fullmatch(pattern, cleaned, flags=re.IGNORECASE):
            return True
    return False


def deduplicate_posts(posts: Iterable[dict]) -> List[dict]:
    """Keep the first occurrence for each unique post URL; fallback to author+text if needed."""
    unique = {}
    for post in posts:
        if not isinstance(post, dict):
            continue
        post_url = str(post.get("post_url") or "").strip()
        author = str(post.get("author") or "").strip()
        text = str(post.get("text") or "").strip()

        if post_url:
            key = ("url", post_url)
        elif author or text:
            key = ("fallback", author, text[:80])
        else:
            continue

        if key not in unique:
            unique[key] = post
    return list(unique.values())


def clean_posts(raw_posts: Iterable[dict]) -> List[dict]:
    """Clean and deduplicate a list of raw posts."""
    if not raw_posts:
        return []

    cleaned = []
    for post in raw_posts:
        if not isinstance(post, dict):
            continue

        text = str(post.get("text") or "")
        text = strip_emojis(text)
        text = strip_links_and_hashtags(text)
        text = text.replace("See less", " ").replace("See more", " ")
        text = normalize_text(text)

        if is_meaningless_post_text(text):
            continue

        post = dict(post)
        post["text"] = text
        post["author"] = str(post.get("author") or "").strip()
        post["post_url"] = str(post.get("post_url") or "").strip()
        cleaned.append(post)

    return deduplicate_posts(cleaned)
