import json

from cleaner import clean_posts
from analyzer import build_summary


def test_clean_posts_removes_noise_and_deduplicates():
    raw_posts = [
        {
            "author": "Page A",
            "text": "أول منشور 🚀 #سوريا https://example.com",
            "post_url": "https://example.com/1",
            "reactions": 10,
            "comments": 2,
            "shares": 1,
        },
        {
            "author": "Page A",
            "text": "أول منشور  #سوريا https://example.com",
            "post_url": "https://example.com/1",
            "reactions": 10,
            "comments": 2,
            "shares": 1,
        },
        {
            "author": "Page B",
            "text": "Photos from Page B's post",
            "post_url": "https://example.com/2",
            "reactions": 0,
            "comments": 0,
            "shares": 0,
        },
    ]

    cleaned = clean_posts(raw_posts)
    assert len(cleaned) == 1
    assert cleaned[0]["text"] == "أول منشور"


def test_summary_aggregates_top_sources():
    posts = [
        {"author": "A", "reactions": 10, "comments": 5, "shares": 2},
        {"author": "A", "reactions": 20, "comments": 3, "shares": 1},
        {"author": "B", "reactions": 5, "comments": 1, "shares": 0},
    ]

    summary = build_summary(posts)
    assert summary["total_posts"] == 3
    assert summary["total_reactions"] == 35
    assert summary["top_sources"][0]["author"] == "A"
