"""Facebook trend extraction logic. This module contains the scraper implementation
and is intentionally separated from the cleaning and analysis pipeline."""

import json
import re
import time
from datetime import datetime, timedelta
from urllib.parse import quote

from scrapling.fetchers import DynamicSession

from config import KEYWORDS_FILE, MAX_IDLE_SCROLLS, POSTS_LIMIT, RAW_POSTS_FILE


def load_existing_posts() -> list:
    """Read previously saved posts to continue the extraction from the last point."""
    try:
        with open(RAW_POSTS_FILE, encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_posts(posts: list) -> None:
    """Persist posts immediately after each new record is added."""
    with open(RAW_POSTS_FILE, "w", encoding="utf-8") as handle:
        json.dump(posts, handle, ensure_ascii=False, indent=2)


def read_keywords() -> list:
    """Read keywords from the text file, one line per keyword."""
    try:
        with open(KEYWORDS_FILE, encoding="utf-8") as handle:
            return [line.strip() for line in handle if line.strip() and not line.strip().startswith("#")]
    except FileNotFoundError:
        return []


def build_search_url(keyword: str) -> str:
    """Build the Facebook search URL for a specific keyword."""
    return f"https://www.facebook.com/search/posts/?q={quote(keyword)}"


def page_has_selector(page, selector: str) -> bool:
    try:
        return page.locator(selector).first.count() > 0
    except Exception:
        return False


def needs_login(page) -> bool:
    """Detect whether Facebook is asking for a manual login."""
    try:
        url = page.url.lower()
    except Exception:
        url = ""
    if "facebook.com/login" in url or "facebook.com/checkpoint" in url:
        return True
    return page_has_selector(page, 'input[name="email"]') or page_has_selector(page, 'input[name="pass"]')


def wait_for_manual_login(page, keyword: str) -> None:
    """Wait for the user to log in manually, then return to the keyword search."""
    if not needs_login(page):
        print("Facebook session is already logged in. Starting extraction...")
        return

    print("Facebook login is required. Please log in manually in the opened browser window.")
    while True:
        input("After completing Facebook login, press Enter here to continue...")
        page.wait_for_timeout(1000)
        if not needs_login(page):
            search_url = build_search_url(keyword)
            try:
                page.goto(search_url, wait_until="domcontentloaded", timeout=60000)
            except Exception:
                pass
            page.wait_for_timeout(3000)
            print("Facebook login detected. Continuing extraction...")
            return
        print("Facebook still appears to require login. Finish login in the browser, then press Enter again.")


def normalize_date(raw: str) -> str:
    """Normalize relative or literal Facebook dates to YYYY-MM-DD format."""
    original = (raw or "").strip()
    if not original:
        return ""

    cleaned = re.sub(r"[\u200b\u200e\u200f\ufeff\u202f\xa0]", " ", original)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    now = datetime.now()

    match = re.fullmatch(r"(\d+)\s*([smhdw])\w*", cleaned, re.IGNORECASE)
    if match:
        value, unit = int(match.group(1)), match.group(2).lower()
        delta = {
            "s": timedelta(seconds=value),
            "m": timedelta(minutes=value),
            "h": timedelta(hours=value),
            "d": timedelta(days=value),
            "w": timedelta(weeks=value),
        }[unit]
        return (now - delta).strftime("%Y-%m-%d")

    match = re.fullmatch(
        r"(a|an|\d+)\s*(second|minute|hour|day|week)s?\s*ago",
        cleaned,
        re.IGNORECASE,
    )
    if match:
        value = 1 if match.group(1).lower() in ("a", "an") else int(match.group(1))
        unit = match.group(2).lower()
        delta = {
            "second": timedelta(seconds=value),
            "minute": timedelta(minutes=value),
            "hour": timedelta(hours=value),
            "day": timedelta(days=value),
            "week": timedelta(weeks=value),
        }[unit]
        return (now - delta).strftime("%Y-%m-%d")

    if cleaned.lower() in ("yesterday", "أمس"):
        return (now - timedelta(days=1)).strftime("%Y-%m-%d")

    for fmt in ("%B %d, %Y", "%B %d at %I:%M %p", "%d %B %Y", "%b %d, %Y", "%b %d at %I:%M %p"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
        if "%Y" not in fmt:
            parsed = parsed.replace(year=now.year)
            if parsed > now:
                parsed = parsed.replace(year=now.year - 1)
        return parsed.strftime("%Y-%m-%d")

    return original


def parse_count(text: str) -> int:
    """Convert forms such as 1.2K and 3M into integers."""
    text = (text or "").strip().upper().replace(",", "")
    match = re.search(r"([\d.]+)\s*([KM]?)", text)
    if not match:
        return 0
    multiplier = {"": 1, "K": 1_000, "M": 1_000_000}[match.group(2)]
    return int(float(match.group(1)) * multiplier)


def extract_time(raw: str) -> str:
    """Extract a 24-hour time value from full date text when it exists."""
    match = re.search(r"(\d{1,2}):(\d{2})\s*([AaPp][Mm])", raw or "")
    if not match:
        return ""
    hour, minute, meridiem = int(match.group(1)), match.group(2), match.group(3).upper()
    if meridiem == "PM" and hour != 12:
        hour += 12
    if meridiem == "AM" and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute}"


def _first_match(pattern: str, text: str) -> str:
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(1) if match else ""


def looks_garbled(text: str) -> bool:
    """Detect visually garbled text that Facebook may present as random letters/numbers."""
    return bool(re.fullmatch(r"[A-Za-z0-9]{15,}", text))


def resolve_labelled_text(container) -> str:
    """Read hidden text from an aria-labelledby reference used by screen readers."""
    parts = []
    labelled_nodes = container.locator("[aria-labelledby]")
    for i in range(labelled_nodes.count()):
        label_id = labelled_nodes.nth(i).get_attribute("aria-labelledby")
        if not label_id:
            continue
        label_el = container.page.locator(f"#{label_id}").first
        if label_el.count():
            parts.append(label_el.inner_text())
    return "".join(parts).strip()


def expand_see_more(article) -> None:
    """Click the 'See more' button inside a post when present."""
    try:
        more_button = article.get_by_role("button", name=re.compile(r"see more|عرض المزيد|المزيد", re.IGNORECASE))
        if more_button.count() > 0:
            more_button.first.click(timeout=2000)
    except Exception:
        pass


def extract_post(article) -> dict:
    expand_see_more(article)

    author = ""
    author_el = article.locator('[data-ad-rendering-role="profile_name"] a').first
    if author_el.count():
        author = author_el.inner_text().strip()

    date_el = article.locator('a[target="_blank"][role="link"]').first
    raw_date = ""
    if date_el.count():
        raw_date = resolve_labelled_text(date_el)
        if not raw_date:
            raw_date = date_el.get_attribute("aria-label") or ""
    date = normalize_date(raw_date)
    post_time = extract_time(raw_date)

    post_url = ""
    link_el = article.locator(
        'a[href*="/posts/"], a[href*="permalink.php"], a[href*="/photo/"]'
    ).first
    if link_el.count():
        href = link_el.get_attribute("href") or ""
        post_url = href if href.startswith("http") else "https://www.facebook.com" + href

    text = ""
    for role in ("story_message", "description", "title"):
        role_el = article.locator(f'[data-ad-rendering-role="{role}"]').first
        if role_el.count():
            candidate = role_el.inner_text().strip()
            if candidate and looks_garbled(candidate):
                candidate = resolve_labelled_text(role_el)
            if candidate and not looks_garbled(candidate):
                text = candidate
                break

    reactions = 0
    reaction_nodes = article.locator('div[aria-label$="people"]')
    for i in range(reaction_nodes.count()):
        label = reaction_nodes.nth(i).get_attribute("aria-label") or ""
        reactions += parse_count(_first_match(r":\s*([\d.,]+[KM]?)\s*people", label))

    return {
        "keyword": "",
        "author": author,
        "date": date,
        "time": post_time,
        "text": text,
        "post_url": post_url,
        "reactions": reactions,
        "comments": 0,
        "shares": 0,
    }


def fetch_comments_and_shares(article) -> tuple:
    """Open the post's dialog and capture comments and shares where available."""
    link_el = article.locator(
        'a[href*="/posts/"], a[href*="permalink.php"], a[href*="/photo/"]'
    ).first
    if not link_el.count():
        return 0, 0

    page = article.page
    comments = shares = 0
    try:
        link_el.scroll_into_view_if_needed(timeout=5000)
        link_el.click(timeout=5000)
        dialog = page.locator('[role="dialog"]:visible').first
        dialog.wait_for(state="visible", timeout=8000)
        page.wait_for_timeout(2000)

        view_post = dialog.get_by_text(re.compile(r"^view post$", re.IGNORECASE))
        if view_post.count():
            view_post.first.click(timeout=3000)
            page.wait_for_timeout(2000)
            dialog = page.locator('[role="dialog"]:visible').first

        body_text = dialog.inner_text()

        precise = _first_match(
            r"[Vv]iew more comments\s*[\r\n]+\s*[\d,.]+\s*of\s*([\d,.]+[KM]?)", body_text
        )
        if precise:
            comments = parse_count(precise)
        else:
            triplet = re.search(
                r"([\d,.]+[KM]?)\s*[\r\n]+\s*([\d,.]+[KM]?)\s*[\r\n]+\s*([\d,.]+[KM]?)\s*[\r\n]+\s*Most relevant",
                body_text,
            )
            if triplet:
                comments = parse_count(triplet.group(2))
                shares = parse_count(triplet.group(3))
    except Exception:
        pass
    finally:
        try:
            page.keyboard.press("Escape")
            page.wait_for_timeout(500)
        except Exception:
            pass

    return comments, shares


def scrape_posts(page, keyword: str, limit: int) -> None:
    """Scrape up to the requested number of posts for a keyword and save them immediately."""
    results = load_existing_posts()
    seen_keys = {(p.get("author", ""), p.get("text", "")[:80]) for p in results}
    added = 0
    idle_rounds = 0

    while added < limit and idle_rounds < MAX_IDLE_SCROLLS:
        articles = page.locator('[aria-posinset]')
        try:
            count = articles.count()
        except Exception as exc:
            print(f"Could not read posts on the page, retrying after scroll: {exc}")
            count = 0

        before_added = added
        for i in range(count):
            if added >= limit:
                break
            article = articles.nth(i)
            try:
                post = extract_post(article)
                if not post["author"] and not post["text"]:
                    continue
                key = (post["author"], post["text"][:80])
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                post["keyword"] = keyword
                post["comments"], post["shares"] = fetch_comments_and_shares(article)
                results.append(post)
                added += 1
                save_posts(results)
                print(f"[{keyword}] Saved post {added}/{limit} (total records: {len(results)})")
            except Exception as exc:
                print(f"Skipping a post because of an error: {exc}")
                continue

        try:
            if count:
                articles.nth(count - 1).scroll_into_view_if_needed(timeout=5000)
                page.wait_for_timeout(500)
            page.mouse.move(640, 400)
            page.mouse.wheel(0, 5000)
            page.evaluate(
                """() => {
                    const root = document.scrollingElement || document.documentElement || document.body;
                    root.scrollTop = root.scrollHeight;
                    window.scrollBy(0, window.innerHeight * 4);
                }"""
            )
            page.wait_for_timeout(2500)
        except Exception as exc:
            print(f"Scrolling failed, retrying if possible: {exc}")

        if added > before_added:
            idle_rounds = 0
        else:
            idle_rounds += 1
            print(f"[{keyword}] No new saved posts after scroll {idle_rounds}/{MAX_IDLE_SCROLLS}.")

    if added >= limit:
        print(f"[{keyword}] Completed target: {added}/{limit} posts saved.")
    else:
        print(f"[{keyword}] Stopped after {idle_rounds} idle scrolls: saved {added}/{limit} posts.")


def make_page_action(keyword: str):
    """Build a page-action callback for the given keyword."""

    def _run(page) -> None:
        wait_for_manual_login(page, keyword)
        scrape_posts(page, keyword, POSTS_LIMIT)

    return _run


def run_scraper() -> None:
    """Run the full scraping process for all keywords configured in keywords.txt."""
    keywords = read_keywords()
    if not keywords:
        print(f"No keywords found in {KEYWORDS_FILE}. Add at least one keyword per line.")
        return

    with DynamicSession(
        headless=False,
        real_chrome=True,
        user_data_dir="fb_profile",
    ) as session:
        for keyword in keywords:
            print(f"Searching for: {keyword}")
            try:
                session.fetch(build_search_url(keyword), page_action=make_page_action(keyword), network_idle=True)
            except Exception as exc:
                print(f"[{keyword}] Search failed, moving to the next keyword: {exc}")

        print("Extraction finished for all keywords. The browser will remain open; press Ctrl+C to exit.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    run_scraper()
