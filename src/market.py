from __future__ import annotations

import logging
import os
from datetime import datetime

import requests

log = logging.getLogger(__name__)


def _yahoo_quote(symbol: str) -> dict | None:
    """Unofficial Yahoo Finance chart endpoint; indicative/delayed data, not exchange-authoritative."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    try:
        r = requests.get(url, params={"range": "5d", "interval": "1d"},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        r.raise_for_status()
        result = r.json()["chart"]["result"]
        if not result:
            return None
        meta = result[0]["meta"]
        quote = result[0]["indicators"]["quote"][0]
        closes = [x for x in quote.get("close", []) if x is not None]
        if not closes:
            return None
        current = float(closes[-1])
        previous = float(closes[-2]) if len(closes) > 1 else float(meta.get("chartPreviousClose", current))
        change = current - previous
        change_pct = (change / previous * 100) if previous else 0.0
        return {"symbol": symbol, "value": current, "previous_close": previous,
                "change": change, "change_pct": change_pct,
                "currency": meta.get("currency", ""),
                "market_state": meta.get("marketState", "unknown"),
                "as_of_epoch": meta.get("regularMarketTime")}
    except Exception as exc:
        log.warning("Market quote failed (%s): %s", symbol, exc)
        return None


def collect_market(cfg: dict) -> dict:
    enabled = os.getenv("ENABLE_MARKET_DATA", "true").lower() not in {"0", "false", "no"}
    if not enabled:
        return {"quotes": [], "watchlist": [], "provider": "disabled"}

    quotes = []
    for item in cfg.get("market", {}).get("symbols", []):
        q = _yahoo_quote(item["symbol"])
        if q:
            q.update({"name": item.get("name", item["symbol"]), "display_currency": item.get("currency", q.get("currency", ""))})
            quotes.append(q)

    watchlist = []
    for item in cfg.get("watchlist", []):
        q = _yahoo_quote(item["symbol"])
        if q:
            q.update({"name": item.get("name", item["symbol"])})
            watchlist.append(q)

    return {"quotes": quotes, "watchlist": watchlist,
            "provider": "Yahoo Finance chart endpoint (indicative; verify against official source)",
            "collected_at": datetime.now().astimezone().isoformat()}
