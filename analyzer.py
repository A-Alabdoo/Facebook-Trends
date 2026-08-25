"""Analyze cleaned Facebook post data and compute core trend metrics."""

from collections import defaultdict
from typing import Iterable, List


def engagement_total(post: dict) -> int:
    """Return the total interaction score for a post."""
    try:
        return int(post.get("reactions", 0) or 0) + int(post.get("comments", 0) or 0) + int(post.get("shares", 0) or 0)
    except (TypeError, ValueError):
        return 0


def average_engagement(posts: Iterable[dict]) -> float:
    """Return the mean engagement score across posts."""
    post_list = list(posts)
    if not post_list:
        return 0.0
    total = sum(engagement_total(post) for post in post_list)
    return round(total / len(post_list), 2)


def top_sources(posts: Iterable[dict], top_n: int = 10) -> List[dict]:
    """Aggregate engagement by author and sort descending by total engagement."""
    grouped = defaultdict(lambda: {"author": "", "total_engagement": 0, "post_count": 0})

    for post in posts:
        author = str(post.get("author") or "Unknown").strip() or "Unknown"
        score = engagement_total(post)
        grouped[author]["author"] = author
        grouped[author]["total_engagement"] += score
        grouped[author]["post_count"] += 1

    ranked = sorted(
        grouped.values(),
        key=lambda item: (-item["total_engagement"], item["author"]),
    )
    return ranked[:top_n]


def build_summary(posts: Iterable[dict]) -> dict:
    """Return a compact summary object with the main trend indicators."""
    post_list = list(posts)
    total_reactions = sum(int(post.get("reactions", 0) or 0) for post in post_list)
    total_comments = sum(int(post.get("comments", 0) or 0) for post in post_list)
    total_shares = sum(int(post.get("shares", 0) or 0) for post in post_list)

    return {
        "total_posts": len(post_list),
        "total_reactions": total_reactions,
        "total_comments": total_comments,
        "total_shares": total_shares,
        "average_engagement": average_engagement(post_list),
        "top_sources": top_sources(post_list, top_n=10),
    }
