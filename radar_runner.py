import argparse
import html
import json
import os
import sys

import httpx
from dotenv import load_dotenv

from sources import (
    fetch_hn_opportunities,
    fetch_reddit_deals,
    fetch_remoteok_opportunities,
    fetch_remotive_opportunities,
)
from storage import (
    fetch_due_public_items,
    get_conn,
    is_seen,
    mark_public_sent,
    record_seen_skipped,
    record_vip_item,
)

load_dotenv()

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def load_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def maybe_groq_boost(item: dict) -> dict:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or item["score"] < 55:
        return item
    try:
        from groq import Groq
        client = Groq(api_key=api_key)
        prompt = (
            f"Evaluate this opportunity for ROI/urgency in 1 short Spanish sentence (max 22 words): "
            f"Title: {item['title']} | Info: {item['compensation_or_deal']} | Source: {item['source']}"
        )
        # Tiered cost/speed routing (RouterArena pattern): deep tier for score >= 85, fast tier otherwise
        if item["score"] >= 85:
            models = ("qwen/qwen3.8-27b", "openai/gpt-oss-20b")
            max_toks = 90
        else:
            models = ("openai/gpt-oss-20b", "qwen/qwen3.8-27b")
            max_toks = 65
        for model_name in models:
            try:
                resp = client.chat.completions.create(
                    model=model_name,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=max_toks,
                    temperature=0.2,
                )
                txt = (resp.choices[0].message.content or "").strip()
                if txt:
                    item["ai_note"] = txt
                    break
            except Exception:
                continue
    except Exception:
        pass
    return item


def format_telegram_alert(item: dict, is_public: bool = False) -> str:
    badge = "📡 RADAR PÚBLICO (+30m)" if is_public else "⚡ ALERTA VIP EN TIEMPO REAL"
    note = f"\n🧠 <i>{html.escape(item['ai_note'])}</i>" if item.get("ai_note") else ""
    cta = "\n\n🔓 <i>Recibe alertas 30 min antes en tiempo real -> /vip</i>" if is_public else ""
    return (
        f"<b>{badge}</b> | Score: <b>{item['score']}/100</b>\n"
        f"🏷 <b>{html.escape(item['category'])}</b> ({html.escape(item['source'])})\n\n"
        f"🔹 <b>{html.escape(item['title'])}</b>\n"
        f"💰 {html.escape(str(item['compensation_or_deal']))}{note}\n"
        f"🔗 {html.escape(item['url'])}{cta}"
    )


def send_telegram(chat_id: str, text: str) -> bool:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        r = httpx.post(
            url,
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=15,
        )
        return r.status_code == 200
    except Exception:
        return False


def send_discord(webhook_url: str, item: dict, is_public: bool = False) -> bool:
    if not webhook_url:
        return False
    prefix = "[PÚBLICO +30m]" if is_public else "[VIP REAL-TIME]"
    embed = {
        "title": f"{prefix} {item['title'][:200]}",
        "url": item["url"],
        "color": 0x94A3B8 if is_public else 0xD9B76F,
        "fields": [
            {"name": "Categoría", "value": item["category"], "inline": True},
            {"name": "Score", "value": f"{item['score']}/100", "inline": True},
            {"name": "Valor / Info", "value": str(item["compensation_or_deal"])[:200], "inline": False},
        ],
    }
    try:
        r = httpx.post(webhook_url, json={"embeds": [embed]}, timeout=15)
        return r.status_code in (200, 204)
    except Exception:
        return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Collect, score, and persist locally without sending Telegram/Discord webhooks.")
    args = parser.parse_args()

    cfg = load_config()
    conn = get_conn()

    candidates = []
    candidates.extend(fetch_remoteok_opportunities(cfg["remote_keywords"], limit=15))
    candidates.extend(fetch_remotive_opportunities(cfg["remote_keywords"], limit=12))
    candidates.extend(fetch_hn_opportunities(limit=12))
    candidates.extend(fetch_reddit_deals(cfg["reddit_subs"], cfg["deal_keywords"], limit=12))

    # Deduplicate in-memory first
    uniq: dict[str, dict] = {}
    for c in candidates:
        uniq[c["item_hash"]] = c
    all_items = sorted(uniq.values(), key=lambda x: x["score"], reverse=True)

    new_items = [it for it in all_items if not is_seen(conn, it["item_hash"])]
    vip_eligible = [it for it in new_items if it["score"] >= cfg["min_vip_score"]][: cfg["max_alerts_per_run"]]
    below_threshold = [it for it in new_items if it not in vip_eligible]

    vip_chat = os.getenv("TELEGRAM_VIP_CHAT_ID", "").strip()
    pub_chat = os.getenv("TELEGRAM_PUBLIC_CHAT_ID", "").strip()
    vip_discord = os.getenv("DISCORD_VIP_WEBHOOK", "").strip()
    pub_discord = os.getenv("DISCORD_PUBLIC_WEBHOOK", "").strip()

    vip_dispatched = 0
    for it in vip_eligible:
        it = maybe_groq_boost(it)
        if not args.dry_run:
            send_telegram(vip_chat, format_telegram_alert(it, is_public=False))
            send_discord(vip_discord, it, is_public=False)
        record_vip_item(conn, it, delay_minutes=int(cfg["public_delay_minutes"]))
        vip_dispatched += 1

    for it in below_threshold:
        record_seen_skipped(conn, it)

    due_public = fetch_due_public_items(conn)
    pub_dispatched = 0
    for it in due_public:
        if not args.dry_run:
            send_telegram(pub_chat, format_telegram_alert(it, is_public=True))
            send_discord(pub_discord, it, is_public=True)
        mark_public_sent(conn, it["item_hash"])
        pub_dispatched += 1

    total_seen = conn.execute("SELECT COUNT(*) FROM seen_items").fetchone()[0]
    conn.close()

    print(
        f"RADAR_RUN dry_run={args.dry_run} | total_fetched={len(all_items)} | "
        f"new_unique={len(new_items)} | vip_queued={vip_dispatched} | "
        f"public_flushed={pub_dispatched} | db_total={total_seen}",
        flush=True,
    )
    if args.dry_run and vip_eligible:
        print("\n--- SAMPLE VIP ALERT ---")
        print(format_telegram_alert(vip_eligible[0], is_public=False))
        print("\n--- SAMPLE PUBLIC (+30m) ALERT ---")
        print(format_telegram_alert(vip_eligible[0], is_public=True))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()
