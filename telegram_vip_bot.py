import os
import time
from datetime import datetime, timezone

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from storage import get_conn, upsert_vip_member

load_dotenv()

app = FastAPI(
    title="Kael Deal Radar VIP Automation Bot",
    version="1.0.0",
    description="Zero-touch Telegram VIP membership, USDT/PayPal/Whop payment verification & auto-expiration server.",
)


def _tg_call(method: str, payload: dict) -> dict:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN not configured"}
    r = httpx.post(f"https://api.telegram.org/bot{token}/{method}", json=payload, timeout=15)
    return r.json()


class PaymentWebhook(BaseModel):
    telegram_user_id: int
    username: str = ""
    payment_rail: str = "usdt_trc20"
    payment_ref: str
    days: int = 30


@app.get("/healthz")
def healthz():
    return {"status": "ok", "service": "kael-deal-radar-vip-bot", "ts": int(time.time())}


@app.post("/webhook/telegram")
def telegram_update(update: dict):
    msg = update.get("message") or update.get("edited_message") or {}
    text = (msg.get("text") or "").strip()
    chat = msg.get("chat") or {}
    user = msg.get("from") or {}
    chat_id = chat.get("id")
    uid = user.get("id")
    if not chat_id:
        return {"ok": True}

    paypal_url = os.getenv("PAYPAL_ME_URL", "https://paypal.me/davidubai").strip().rstrip("/")
    usdt_addr = os.getenv("USDT_TRC20_ADDRESS", "TBmBn6v5Yr1F4VwvZQ19KpsLmtf1Vm9Lu5").strip()
    whop_url = os.getenv("WHOP_CHECKOUT_URL", "").strip()

    if text.startswith("/start") or text.startswith("/vip"):
        whop_line = f"🌐 <b>Tarjeta / Whop:</b> {whop_url}?d={uid}\n" if whop_url and "your-vip-pass" not in whop_url else ""
        reply = (
            "⚡ <b>Kael Alpha Radar VIP</b>\n\n"
            "Recibe contratos remotos AI/Tech ($80K+) y chollos SaaS/Dominios <b>30 minutos antes</b> que el canal público.\n\n"
            f"💳 <b>PayPal directo ($19/mes):</b> {paypal_url}/19\n"
            f"🪙 <b>USDT (TRC20 / Binance):</b> <code>{usdt_addr}</code> ($19/mes)\n"
            f"{whop_line}\n"
            f"🆔 Tu ID Telegram: <code>{uid}</code>\n"
            "Tras pagar, responde aquí con tu referencia / TXID (o espera la confirmación automática) y usa /status para verificar tu acceso."
        )
        _tg_call("sendMessage", {"chat_id": chat_id, "text": reply, "parse_mode": "HTML"})
    elif text.startswith("/status"):
        conn = get_conn()
        row = conn.execute("SELECT status, expires_at FROM vip_members WHERE telegram_user_id=?", (uid,)).fetchone()
        conn.close()
        if row:
            reply = f"✅ Estado VIP: <b>{row['status']}</b> | Expira: <code>{row['expires_at']}</code>"
        else:
            reply = "ℹ️ No tienes membresía VIP activa aún. Envía /vip para activar acceso inmediato."
        _tg_call("sendMessage", {"chat_id": chat_id, "text": reply, "parse_mode": "HTML"})
    return {"ok": True}


@app.post("/webhook/payment")
def payment_verified(
    payload: PaymentWebhook,
    x_webhook_secret: str | None = Header(default=None),
):
    expected = os.getenv("PAYMENT_WEBHOOK_SECRET", "").strip()
    if expected and x_webhook_secret != expected:
        raise HTTPException(status_code=401, detail="Invalid payment webhook secret")

    vip_chat_id = os.getenv("TELEGRAM_VIP_CHAT_ID", "").strip()
    invite_link = ""
    if vip_chat_id and os.getenv("TELEGRAM_BOT_TOKEN"):
        res = _tg_call(
            "createChatInviteLink",
            {
                "chat_id": vip_chat_id,
                "member_limit": 1,
                "expire_date": int(time.time()) + 86400,
                "name": f"vip_{payload.telegram_user_id}",
            },
        )
        if res.get("ok"):
            invite_link = res["result"]["invite_link"]

    conn = get_conn()
    expires = upsert_vip_member(
        conn,
        telegram_user_id=payload.telegram_user_id,
        username=payload.username,
        payment_rail=payload.payment_rail,
        payment_ref=payload.payment_ref,
        invite_link=invite_link,
        days=payload.days,
    )
    conn.close()

    if invite_link:
        _tg_call(
            "sendMessage",
            {
                "chat_id": payload.telegram_user_id,
                "text": f"✅ Pago verificado ({payload.payment_rail}).\n🔐 Tu enlace VIP (1 uso): {invite_link}\n📅 Vigente hasta: {expires}",
            },
        )
    return {"ok": True, "invite_link": invite_link or "pending_bot_token", "expires_at": expires}


@app.post("/cron/expire-members")
def expire_members(x_webhook_secret: str | None = Header(default=None)):
    expected = os.getenv("PAYMENT_WEBHOOK_SECRET", "").strip()
    if expected and x_webhook_secret != expected:
        raise HTTPException(status_code=401, detail="Unauthorized")

    now_iso = datetime.now(timezone.utc).isoformat()
    vip_chat_id = os.getenv("TELEGRAM_VIP_CHAT_ID", "").strip()
    conn = get_conn()
    expired = conn.execute(
        "SELECT telegram_user_id FROM vip_members WHERE status='active' AND expires_at < ?",
        (now_iso,),
    ).fetchall()
    removed = 0
    for row in expired:
        uid = row["telegram_user_id"]
        if vip_chat_id and os.getenv("TELEGRAM_BOT_TOKEN"):
            _tg_call("banChatMember", {"chat_id": vip_chat_id, "user_id": uid})
            _tg_call("unbanChatMember", {"chat_id": vip_chat_id, "user_id": uid, "only_if_banned": True})
        conn.execute("UPDATE vip_members SET status='expired' WHERE telegram_user_id=?", (uid,))
        removed += 1
    conn.commit()
    conn.close()
    return {"ok": True, "expired_removed": removed}
