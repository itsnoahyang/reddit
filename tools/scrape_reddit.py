#!/usr/bin/env python3
"""
Reddit Research Scraper
-----------------------
Pulls posts and top comments from specified subreddits for market research.
Outputs verbatim language to .tmp/ for Claude to read and analyze.

Usage:
  python3 tools/scrape_reddit.py --query "knee pain" --subreddits over40 loseit chronicpain
  python3 tools/scrape_reddit.py --query "knee pain strengthen" --subreddits kneesovertoesguy osteoarthritis --limit 30
  python3 tools/scrape_reddit.py --query "knee brace doesn't work" --sort top --time year

Credentials:
  Set REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, REDDIT_USER_AGENT in .env
  Get credentials at: https://www.reddit.com/prefs/apps (create a "script" app)
"""

import os
import sys
import json
import argparse
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

try:
    import praw
except ImportError:
    print("ERROR: praw not installed. Run: pip3 install praw")
    sys.exit(1)

load_dotenv()

# ── Config ──────────────────────────────────────────────────────────────────

CLIENT_ID     = os.getenv("REDDIT_CLIENT_ID")
CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET")
USER_AGENT    = os.getenv("REDDIT_USER_AGENT", "novryn-research-bot/1.0")

# ── Helpers ─────────────────────────────────────────────────────────────────

def check_credentials():
    if not CLIENT_ID or not CLIENT_SECRET:
        print("\n❌  Reddit credentials not found in .env")
        print("\nTo fix this:")
        print("  1. Go to https://www.reddit.com/prefs/apps")
        print("  2. Click 'create another app' → choose 'script'")
        print("  3. Name it anything, set redirect URI to http://localhost:8080")
        print("  4. Copy your client_id (under the app name) and client_secret")
        print("  5. Add to .env:")
        print("       REDDIT_CLIENT_ID=your_client_id_here")
        print("       REDDIT_CLIENT_SECRET=your_client_secret_here")
        print("       REDDIT_USER_AGENT=novryn-research-bot/1.0")
        sys.exit(1)


def init_reddit():
    return praw.Reddit(
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        user_agent=USER_AGENT,
    )


def scrape_subreddit(reddit, subreddit_name, query, limit, sort, time_filter):
    """Search a subreddit and return posts with top comments."""
    results = []
    sub = reddit.subreddit(subreddit_name)

    try:
        posts = sub.search(query, sort=sort, time_filter=time_filter, limit=limit)
    except Exception as e:
        print(f"  ⚠  Could not search r/{subreddit_name}: {e}")
        return results

    for post in posts:
        if post.score < 2:
            continue

        post_data = {
            "subreddit": subreddit_name,
            "title": post.title,
            "score": post.score,
            "url": f"https://reddit.com{post.permalink}",
            "body": post.selftext.strip() if post.selftext else "",
            "comments": [],
        }

        # Pull top comments (skip mod/bot/deleted)
        try:
            post.comments.replace_more(limit=0)
            for comment in post.comments.list()[:15]:
                if (
                    hasattr(comment, "body")
                    and comment.body not in ("[deleted]", "[removed]")
                    and len(comment.body) > 30
                    and comment.score >= 1
                ):
                    post_data["comments"].append({
                        "body": comment.body.strip(),
                        "score": comment.score,
                    })
        except Exception:
            pass

        results.append(post_data)

    return results


def format_output(all_results, query, subreddits):
    """Format results as readable text for Claude to analyze."""
    lines = []
    lines.append("=" * 70)
    lines.append(f"REDDIT RESEARCH DUMP")
    lines.append(f"Query: {query}")
    lines.append(f"Subreddits: {', '.join(subreddits)}")
    lines.append(f"Pulled: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"Total posts: {len(all_results)}")
    lines.append("=" * 70)
    lines.append("")

    for i, post in enumerate(all_results, 1):
        lines.append(f"── POST {i} ── r/{post['subreddit']} ── ↑{post['score']}")
        lines.append(f"TITLE: {post['title']}")
        lines.append(f"URL: {post['url']}")
        if post["body"]:
            lines.append(f"BODY:")
            lines.append(post["body"][:1500])  # cap long posts
        if post["comments"]:
            lines.append(f"TOP COMMENTS ({len(post['comments'])}):")
            for c in post["comments"]:
                lines.append(f"  [↑{c['score']}] {c['body'][:500]}")
                lines.append("")
        lines.append("")

    return "\n".join(lines)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Scrape Reddit for market research")
    parser.add_argument("--query", required=True, help="Search query")
    parser.add_argument("--subreddits", nargs="+", required=True, help="Subreddit names (no r/)")
    parser.add_argument("--limit", type=int, default=20, help="Posts per subreddit (default: 20)")
    parser.add_argument("--sort", default="top", choices=["top", "hot", "new", "relevance"], help="Sort order")
    parser.add_argument("--time", default="year", choices=["hour", "day", "week", "month", "year", "all"], help="Time filter")
    parser.add_argument("--output", default=None, help="Output file path (default: .tmp/reddit_[timestamp].txt)")
    args = parser.parse_args()

    check_credentials()

    # Ensure .tmp exists
    tmp_dir = Path(".tmp")
    tmp_dir.mkdir(exist_ok=True)

    output_path = args.output or f".tmp/reddit_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"

    print(f"\n🔍  Searching Reddit for: \"{args.query}\"")
    print(f"    Subreddits: {', '.join(args.subreddits)}")
    print(f"    Sort: {args.sort} / Time: {args.time} / Limit: {args.limit}/subreddit\n")

    reddit = init_reddit()
    all_results = []

    for sub in args.subreddits:
        print(f"  Scraping r/{sub}...", end=" ", flush=True)
        results = scrape_subreddit(reddit, sub, args.query, args.limit, args.sort, args.time)
        print(f"{len(results)} posts")
        all_results.extend(results)

    if not all_results:
        print("\n⚠  No results found. Try broader search terms or different subreddits.")
        sys.exit(0)

    output = format_output(all_results, args.query, args.subreddits)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(output)

    print(f"\n✅  Done — {len(all_results)} posts saved to {output_path}")
    print(f"    Total characters: {len(output):,}")
    print(f"\n    Feed this file to Claude for analysis.")


if __name__ == "__main__":
    main()
