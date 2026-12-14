import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote_plus

import httpx

from storage import make_item_hash

UA = "KaelDealRadar/1.0 (automated opportunity aggregator)"


def _get_json(url: str, timeout: int = 18) -> Any:
    with httpx.Client(follow_redirects=True, timeout=timeout, headers={"User-Agent": UA}) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.json()


def fetch_remoteok_opportunities(keywords: list[str], limit: int = 15) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        data = _get_json("https://remoteok.com/api")
        for job in data[1:80]:
            if not isinstance(job, dict) or not job.get("position"):
                continue
            title = (job.get("position") or "").strip()
            company = (job.get("company") or "RemoteCo").strip()
            tags = [str(t).lower() for t in (job.get("tags") or [])]
            sal_min = int(job.get("salary_min") or 0)
            sal_max = int(job.get("salary_max") or 0)
            blob = f"{title} {' '.join(tags)}".lower()
            kw_hits = [k for k in keywords if k in blob]
            if not kw_hits and sal_max < 70000:
                continue

            score = 45 + min(len(kw_hits) * 10, 30)
            if sal_max >= 120000 or sal_min >= 90000:
                score += 20
            elif sal_max >= 70000:
                score += 10

            url = job.get("apply_url") or job.get("url") or f"https://remoteok.com/l/{job.get('id')}"
            sal_txt = f"${sal_min:,}-${sal_max:,}/yr" if sal_max else "Comp. competitiva / contrato"
            items.append({
                "item_hash": make_item_hash("remoteok", str(job.get("id") or url)),
                "source": "RemoteOK",
                "category": "High-Pay Remote / AI Contract",
                "title": f"{title} @ {company}",
                "compensation_or_deal": sal_txt,
                "url": url,
                "tags": kw_hits[:5] or tags[:5],
                "score": min(score, 100),
                "summary": re.sub(r"<[^>]+>", " ", (job.get("description") or ""))[:220].strip(),
            })
    except Exception:
        pass
    items.sort(key=lambda x: x["score"], reverse=True)
    return items[:limit]


def fetch_remotive_opportunities(keywords: list[str], limit: int = 12) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        data = _get_json("https://remotive.com/api/remote-jobs?limit=40")
        for job in data.get("jobs", []):
            title = (job.get("title") or "").strip()
            company = (job.get("company_name") or "").strip()
            sal = (job.get("salary") or "").strip()
            cat = (job.get("category") or "").lower()
            blob = f"{title} {cat} {' '.join(job.get('tags') or [])}".lower()
            kw_hits = [k for k in keywords if k in blob]
            if not kw_hits:
                continue
            score = 50 + min(len(kw_hits) * 10, 30) + (15 if sal else 0)
            items.append({
                "item_hash": make_item_hash("remotive", str(job.get("id") or job.get("url"))),
                "source": "Remotive",
                "category": "Remote Tech / AI Opportunity",
                "title": f"{title} @ {company}",
                "compensation_or_deal": sal or "Worldwide / Remote",
                "url": job.get("url") or "",
                "tags": kw_hits[:5],
                "score": min(score, 100),
                "summary": re.sub(r"<[^>]+>", " ", (job.get("description") or ""))[:220].strip(),
            })
    except Exception:
        pass
    items.sort(key=lambda x: x["score"], reverse=True)
    return items[:limit]


def fetch_hn_opportunities(limit: int = 12) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        cutoff = int((datetime.now(timezone.utc) - timedelta(days=7)).timestamp())
        q = quote_plus("Show HN AI OR Ask HN hiring OR remote contract")
        data = _get_json(
            f"https://hn.algolia.com/api/v1/search_by_date?query={q}&tags=story&numericFilters=created_at_i>{cutoff}&hitsPerPage=30"
        )
        for h in data.get("hits", []):
            title = (h.get("title") or "").strip()
            pts = int(h.get("points") or 0)
            cmts = int(h.get("num_comments") or 0)
            score = 50 + min(pts, 35) + min(cmts, 15)
            url = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
            items.append({
                "item_hash": make_item_hash("hn", str(h.get("objectID"))),
                "source": "HackerNews",
                "category": "AI Launch / Contract Signal",
                "title": title,
                "compensation_or_deal": f"{pts} pts | {cmts} comentarios",
                "url": url,
                "tags": ["hn", "tech"],
                "score": min(score, 100),
                "summary": f"HN discussion: https://news.ycombinator.com/item?id={h.get('objectID')}",
            })
    except Exception:
        pass
    items.sort(key=lambda x: x["score"], reverse=True)
    return items[:limit]


def fetch_reddit_deals(subreddits: list[str], deal_keywords: list[str], limit: int = 12) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for sub in subreddits[:4]:
        try:
            data = _get_json(f"https://www.reddit.com/r/{sub}/new.json?limit=15")
            for ch in data.get("data", {}).get("children", []):
                d = ch.get("data", {})
                title = (d.get("title") or "").strip()
                txt = (d.get("selftext") or "").strip()
                blob = f"{title} {txt[:400]}".lower()
                hits = [k for k in deal_keywords if k in blob]
                ups = int(d.get("ups") or 0)
                score = 45 + min(len(hits) * 10, 30) + min(ups, 20)
                if sub.lower() == "lifetimedeals":
                    score += 15
                items.append({
                    "item_hash": make_item_hash("reddit", str(d.get("id"))),
                    "source": f"r/{sub}",
                    "category": "SaaS Deal / Micro-Asset",
                    "title": title,
                    "compensation_or_deal": f"{ups} upvotes | {', '.join(hits[:3]) or sub}",
                    "url": "https://www.reddit.com" + (d.get("permalink") or ""),
                    "tags": hits[:4] or [sub],
                    "score": min(score, 100),
                    "summary": txt[:200],
                })
        except Exception:
            continue

    if not items:
        for tag in ("saas", "startup", "ai", "opensource"):
            try:
                arts = _get_json(f"https://dev.to/api/articles?tag={tag}&per_page=8", timeout=12)
                for art in arts:
                    title = (art.get("title") or "").strip()
                    desc = (art.get("description") or "").strip()
                    blob = f"{title} {desc}".lower()
                    hits = [k for k in deal_keywords if k in blob]
                    reacts = int(art.get("public_reactions_count") or 0)
                    score = 52 + min(len(hits) * 10, 28) + min(reacts, 20)
                    items.append({
                        "item_hash": make_item_hash("devto", str(art.get("id"))),
                        "source": f"dev.to/#{tag}",
                        "category": "SaaS Launch / Tooling Signal",
                        "title": title,
                        "compensation_or_deal": f"{reacts} reactions | {', '.join(hits[:3]) or tag}",
                        "url": art.get("url") or "",
                        "tags": hits[:4] or [tag],
                        "score": min(score, 100),
                        "summary": desc[:200],
                    })
            except Exception:
                continue
        try:
            lob = _get_json("https://lobste.rs/t/ai.json", timeout=12)
            for post in lob[:8]:
                title = (post.get("title") or "").strip()
                pts = int(post.get("score") or 0)
                score = 55 + min(pts, 35)
                items.append({
                    "item_hash": make_item_hash("lobsters", str(post.get("short_id"))),
                    "source": "Lobsters",
                    "category": "Tech / AI Tooling Deal",
                    "title": title,
                    "compensation_or_deal": f"{pts} pts | {post.get('comment_count', 0)} comments",
                    "url": post.get("url") or post.get("comments_url") or "",
                    "tags": list(post.get("tags") or [])[:4],
                    "score": min(score, 100),
                    "summary": post.get("comments_url") or "",
                })
        except Exception:
            pass

    items.sort(key=lambda x: x["score"], reverse=True)
    return items[:limit]
