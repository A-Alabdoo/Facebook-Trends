import json

from analyzer import build_summary
from cleaner import clean_posts
from config import FINAL_OUTPUT_FILE, RAW_POSTS_FILE
from exporter import export_report
from scraper import run_scraper


def load_raw_posts(path: str = RAW_POSTS_FILE):
    """Load the raw posts JSON if it exists."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def main() -> None:
    """Run the full pipeline: scrape -> clean -> analyze -> export."""
    try:
        raw_posts = load_raw_posts()
        if not raw_posts:
            print("[1/4] No raw data found. Starting extraction...")
            try:
                run_scraper()
                raw_posts = load_raw_posts()
            except Exception as exc:
                print(f"Extraction failed: {exc}")
                return
        else:
            print("[1/4] Existing raw data found. Using the current data.")

        print("[2/4] Cleaning data...")
        cleaned_posts = clean_posts(raw_posts)

        print("[3/4] Analyzing trends...")
        summary = build_summary(cleaned_posts)

        print("[4/4] Exporting report...")
        export_report(cleaned_posts, summary, FINAL_OUTPUT_FILE)
        print(f"Final report saved to {FINAL_OUTPUT_FILE}")
        print(f"Summary: {summary}")
    except Exception as exc:
        print(f"Pipeline failed: {exc}")


if __name__ == "__main__":
    main()
