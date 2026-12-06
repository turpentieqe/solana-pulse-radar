import json
import urllib.request
from typing import Any

from coingecko_client import _read_env_key

TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
KNOWN_MINTS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": {"symbol": "USDC", "cg_id": "usd-coin"},
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": {"symbol": "USDT", "cg_id": "tether"},
    "So11111111111111111111111111111111111111112": {"symbol": "WSOL", "cg_id": "solana"},
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN": {"symbol": "JUP", "cg_id": "jupiter-exchange-solana"},
}


def _rpc_call(method: str, params: list[Any]) -> Any:
    rpc_url = _read_env_key("SOLANA_RPC_URL") or "https://api.mainnet-beta.solana.com"
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode("utf-8")
    req = urllib.request.Request(
        rpc_url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "SolanaPulseRadar/1.0"},
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    if "error" in res:
        raise ValueError(res["error"].get("message", "Solana RPC error"))
    return res.get("result")


def inspect_wallet(address: str, sol_price_usd: float = 0.0) -> dict[str, Any]:
    """Fetch live SOL balance and SPL token accounts from Solana Mainnet RPC."""
    addr = address.strip()
    if len(addr) < 32 or len(addr) > 48:
        raise ValueError("Invalid Solana address length")

    bal_res = _rpc_call("getBalance", [addr])
    lamports = int((bal_res or {}).get("value") or 0)
    sol_amount = round(lamports / 1e9, 6)
    sol_usd = round(sol_amount * sol_price_usd, 2) if sol_price_usd > 0 else None

    tok_res = _rpc_call(
        "getTokenAccountsByOwner",
        [addr, {"programId": TOKEN_PROGRAM_ID}, {"encoding": "jsonParsed"}],
    )
    spl_holdings = []
    for item in (tok_res or {}).get("value", []):
        info = (((item.get("account") or {}).get("data") or {}).get("parsed") or {}).get("info") or {}
        mint = info.get("mint") or ""
        token_amt = (info.get("tokenAmount") or {})
        ui_amt = float(token_amt.get("uiAmount") or 0.0)
        if ui_amt <= 0:
            continue
        known = KNOWN_MINTS.get(mint, {})
        spl_holdings.append({
            "mint": mint,
            "symbol": known.get("symbol") or f"{mint[:4]}...{mint[-4:]}",
            "amount": ui_amt,
        })

    return {
        "address": addr,
        "sol_balance": sol_amount,
        "sol_usd": sol_usd,
        "spl_tokens": spl_holdings,
        "spl_count": len(spl_holdings),
    }
