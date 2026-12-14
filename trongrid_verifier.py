import os
import re
from typing import Any

import httpx

USDT_TRC20_CONTRACT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
DEFAULT_WALLET = "TBmBn6v5Yr1F4VwvZQ19KpsLmtf1Vm9Lu5"
TXID_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _query_trongrid(wallet: str) -> tuple[int, list[dict[str, Any]]]:
    url = f"https://api.trongrid.io/v1/accounts/{wallet}/transactions/trc20?only_confirmed=true&limit=50"
    headers = {"Accept": "application/json", "User-Agent": "KaelDealRadar/1.0"}
    api_key = os.getenv("TRONGRID_API_KEY", "").strip()
    if api_key:
        headers["TRON-PRO-API-KEY"] = api_key
    r = httpx.get(url, headers=headers, timeout=15)
    if r.status_code != 200:
        return r.status_code, []
    return r.status_code, r.json().get("data", []) or []


def _query_tronscan(wallet: str) -> tuple[int, list[dict[str, Any]]]:
    url = (
        "https://apilist.tronscanapi.com/api/filter/trc20/transfers"
        f"?limit=50&start=0&toAddress={wallet}&confirm=true"
    )
    headers = {"Accept": "application/json", "User-Agent": "KaelDealRadar/1.0"}
    r = httpx.get(url, headers=headers, timeout=15)
    if r.status_code != 200:
        return r.status_code, []
    raw_list = r.json().get("token_transfers", []) or []
    normalized: list[dict[str, Any]] = []
    for t in raw_list:
        tinfo = t.get("tokenInfo") or {}
        normalized.append({
            "transaction_id": t.get("transaction_id", ""),
            "to": t.get("to_address", ""),
            "from": t.get("from_address", ""),
            "value": str(t.get("quant", "0")),
            "block_timestamp": t.get("block_ts", 0),
            "token_info": {
                "address": tinfo.get("tokenId") or t.get("contract_address", ""),
                "decimals": int(tinfo.get("tokenDecimal", 6) or 6),
                "symbol": tinfo.get("tokenAbbr", ""),
            },
        })
    return r.status_code, normalized


def check_trongrid_health(wallet: str | None = None) -> dict[str, Any]:
    target = (wallet or os.getenv("USDT_TRC20_ADDRESS") or DEFAULT_WALLET).strip()
    try:
        st, txs = _query_trongrid(target)
        if st == 200:
            return {"ok": True, "provider": "trongrid", "status_code": st, "wallet": target, "recent_trc20_count": len(txs)}
    except Exception as e:
        tg_err = str(e)
    else:
        tg_err = f"HTTP {st}"

    try:
        st2, txs2 = _query_tronscan(target)
        return {
            "ok": st2 == 200,
            "provider": "tronscan_fallback",
            "trongrid_note": tg_err,
            "status_code": st2,
            "wallet": target,
            "recent_trc20_count": len(txs2),
        }
    except Exception as e2:
        return {"ok": False, "provider": "none", "wallet": target, "error": f"trongrid={tg_err}; tronscan={e2}"}


def verify_usdt_trc20_tx(
    txid: str,
    expected_wallet: str | None = None,
    min_usdt: float = 19.0,
) -> dict[str, Any]:
    clean_txid = (txid or "").strip()
    if not TXID_RE.match(clean_txid):
        return {"ok": False, "reason": "Formato TXID inválido (deben ser 64 caracteres hexadecimales TRON)."}

    target_wallet = (expected_wallet or os.getenv("USDT_TRC20_ADDRESS") or DEFAULT_WALLET).strip()
    txs: list[dict[str, Any]] = []
    provider = "trongrid"
    try:
        st, txs = _query_trongrid(target_wallet)
        if st != 200:
            provider = "tronscan"
            _, txs = _query_tronscan(target_wallet)
    except Exception:
        try:
            provider = "tronscan"
            _, txs = _query_tronscan(target_wallet)
        except Exception as exc:
            return {"ok": False, "reason": f"Error consultando red TRON: {exc}"}

    for tx in txs:
        tid = (tx.get("transaction_id") or "").strip().lower()
        if tid != clean_txid.lower():
            continue
        tinfo = tx.get("token_info") or {}
        contract = (tinfo.get("address") or "").strip()
        if contract != USDT_TRC20_CONTRACT:
            return {"ok": False, "reason": f"Token inválido ({contract}); solo se acepta USDT TRC20 oficial."}
        to_addr = (tx.get("to") or "").strip()
        if to_addr != target_wallet:
            return {"ok": False, "reason": "La transacción no apunta a la wallet oficial del canal."}
        decimals = int(tinfo.get("decimals", 6) or 6)
        amount = int(tx.get("value") or 0) / (10 ** decimals)
        if amount < min_usdt:
            return {"ok": False, "reason": f"Monto insuficiente: {amount:.2f} USDT (mínimo {min_usdt:.2f} USDT)."}
        return {
            "ok": True,
            "provider": provider,
            "txid": clean_txid,
            "amount_usdt": round(amount, 6),
            "from_addr": tx.get("from", ""),
            "block_timestamp": tx.get("block_timestamp", 0),
            "reason": "verified",
        }

    return {
        "ok": False,
        "reason": "TXID no encontrada aún como confirmada en los últimos movimientos TRC20. Espera 30s e intenta /paid <TXID>.",
    }
