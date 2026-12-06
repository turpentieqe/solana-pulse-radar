import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CACHE_DIR = Path(__file__).parent / "cache"
CACHE_TTL_SEC = 120


def _read_env_key(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.strip().startswith(f"{name}="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _http_get_json(url: str, headers: dict[str, str] | None = None, cache_name: str | None = None) -> Any:
    if cache_name:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cp = CACHE_DIR / f"{cache_name}.json"
        if cp.exists() and (time.time() - cp.stat().st_mtime) < CACHE_TTL_SEC:
            return json.loads(cp.read_text(encoding="utf-8"))

    req_headers = {"User-Agent": "SolanaPulseRadar/1.0", "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if cache_name:
        cp = CACHE_DIR / f"{cache_name}.json"
        cp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def _cg_get(path: str, cache_name: str) -> Any:
    api_key = _read_env_key("COINGECKO_API_KEY")
    if api_key:
        url = f"https://pro-api.coingecko.com/api/v3{path}"
        headers = {"x-cg-pro-api-key": api_key}
    else:
        url = f"https://api.coingecko.com/api/v3{path}"
        headers = None
    return _http_get_json(url, headers=headers, cache_name=cache_name)


def score_pool(attrs: dict[str, Any]) -> dict[str, Any]:
    """Compute liquidity survival & risk metrics for a Solana DEX pool."""
    reserve_usd = float(attrs.get("reserve_in_usd") or 0.0)
    fdv_usd = float(attrs.get("fdv_usd") or 0.0)
    vol_24h = float((attrs.get("volume_usd") or {}).get("h24") or 0.0)
    price_chg_24h = float((attrs.get("price_change_percentage") or {}).get("h24") or 0.0)

    txns_h24 = (attrs.get("transactions") or {}).get("h24") or {}
    buys = int(txns_h24.get("buys") or 0)
    sells = int(txns_h24.get("sells") or 0)
    total_tx = buys + sells
    buy_ratio = round((buys / total_tx) * 100, 1) if total_tx > 0 else 50.0

    fdv_liq_ratio = round(fdv_usd / reserve_usd, 2) if reserve_usd > 0 and fdv_usd > 0 else 0.0
    vol_liq_ratio = round(vol_24h / reserve_usd, 2) if reserve_usd > 0 else 0.0

    created_raw = attrs.get("pool_created_at") or ""
    age_hours = None
    if created_raw:
        try:
            dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
            age_hours = round((datetime.now(timezone.utc) - dt).total_seconds() / 3600, 1)
        except Exception:
            pass

    risk_flags: list[str] = []
    risk_score = 0
    if reserve_usd < 10_000:
        risk_flags.append("Thin Liquidity (<$10k)")
        risk_score += 40
    elif reserve_usd < 50_000:
        risk_flags.append("Low Liquidity (<$50k)")
        risk_score += 20

    if fdv_liq_ratio > 30:
        risk_flags.append(f"High FDV/Liq ({fdv_liq_ratio}x)")
        risk_score += 30
    if total_tx >= 20 and (buy_ratio > 85 or buy_ratio < 20):
        risk_flags.append(f"Skewed Flow ({buy_ratio}% buys)")
        risk_score += 20
    if age_hours is not None and age_hours < 6:
        risk_flags.append("Fresh (<6h)")
        risk_score += 10

    tier = "HIGH RISK" if risk_score >= 50 else ("MODERATE" if risk_score >= 25 else "HEALTHY")
    return {
        "name": attrs.get("name") or "Unknown Pool",
        "address": attrs.get("address") or "",
        "price_usd": float(attrs.get("base_token_price_usd") or 0.0),
        "reserve_usd": round(reserve_usd, 2),
        "fdv_usd": round(fdv_usd, 2),
        "volume_24h": round(vol_24h, 2),
        "price_change_24h": round(price_chg_24h, 2),
        "fdv_liq_ratio": fdv_liq_ratio,
        "vol_liq_ratio": vol_liq_ratio,
        "buys_24h": buys,
        "sells_24h": sells,
        "buy_ratio": buy_ratio,
        "age_hours": age_hours,
        "risk_score": min(risk_score, 100),
        "risk_tier": tier,
        "risk_flags": risk_flags,
    }


def get_solana_pulse_snapshot() -> dict[str, Any]:
    """Build combined narrative rotation + pool survival snapshot from CoinGecko & GeckoTerminal."""
    markets = _cg_get(
        "/coins/markets?vs_currency=usd&category=solana-ecosystem&order=volume_desc&per_page=25&page=1",
        cache_name="cg_solana_markets",
    )
    trending_raw = _http_get_json(
        "https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?page=1",
        cache_name="gt_solana_trending",
    )
    new_raw = _http_get_json(
        "https://api.geckoterminal.com/api/v2/networks/solana/new_pools?page=1",
        cache_name="gt_solana_new",
    )

    tokens = []
    sol_price = 0.0
    total_mcap = 0.0
    total_vol = 0.0
    for c in markets:
        mcap = float(c.get("market_cap") or 0.0)
        vol = float(c.get("total_volume") or 0.0)
        price = float(c.get("current_price") or 0.0)
        chg = float(c.get("price_change_percentage_24h") or 0.0)
        if (c.get("id") or "") == "solana":
            sol_price = price
        total_mcap += mcap
        total_vol += vol
        turnover = round((vol / mcap) * 100, 2) if mcap > 0 else 0.0
        tokens.append({
            "id": c.get("id"),
            "symbol": (c.get("symbol") or "").upper(),
            "name": c.get("name"),
            "price_usd": price,
            "market_cap": mcap,
            "volume_24h": vol,
            "change_24h": round(chg, 2),
            "turnover_pct": turnover,
        })

    trending_pools = [score_pool(p.get("attributes") or {}) for p in trending_raw.get("data", [])[:15]]
    new_pools = [score_pool(p.get("attributes") or {}) for p in new_raw.get("data", [])[:15]]

    # Generate concise daily narrative recap markdown
    gainers = sorted(tokens, key=lambda x: x["change_24h"], reverse=True)[:3]
    losers = sorted(tokens, key=lambda x: x["change_24h"])[:3]
    healthy_new = [p for p in new_pools if p["risk_tier"] == "HEALTHY"]
    high_risk_new = [p for p in new_pools if p["risk_tier"] == "HIGH RISK"]

    recap_lines = [
        f"# Solana Pulse Daily Recap ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})",
        "",
        f"- **SOL Spot Price:** `${sol_price:,.2f}`",
        f"- **Top-25 Solana Ecosystem MCap:** `${total_mcap / 1e9:,.2f}B` | **24h Vol:** `${total_vol / 1e9:,.2f}B`",
        f"- **Top 24h Movers:** " + ", ".join(f"`{t['symbol']}` ({t['change_24h']:+.2f}%)" for t in gainers),
        f"- **24h Laggards:** " + ", ".join(f"`{t['symbol']}` ({t['change_24h']:+.2f}%)" for t in losers),
        f"- **New Pool Survival Sample ({len(new_pools)} pools):** `{len(healthy_new)}` Healthy, `{len(high_risk_new)}` High Risk",
        "",
        "_Data Attribution: Powered by CoinGecko API & GeckoTerminal Solana Onchain API._",
    ]

    return {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "api_mode": "Pro/Analyst" if _read_env_key("COINGECKO_API_KEY") else "Public",
        "summary": {
            "sol_price_usd": sol_price,
            "top25_mcap_usd": round(total_mcap, 2),
            "top25_volume_24h_usd": round(total_vol, 2),
            "healthy_new_pools": len(healthy_new),
            "high_risk_new_pools": len(high_risk_new),
        },
        "tokens": tokens,
        "trending_pools": trending_pools,
        "new_pools": new_pools,
        "recap_markdown": "\n".join(recap_lines),
    }
