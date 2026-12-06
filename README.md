# Solana Pulse — Narrative Rotation & Pool Survival Radar

Real-time Solana analytics dashboard combining **CoinGecko API** market rotation metrics, **GeckoTerminal Solana Onchain API** DEX pool survival scoring, and **Solana Mainnet RPC + Phantom** wallet inspection.

## Quick Setup

```bash
cp .env.example .env
# Optional: add COINGECKO_API_KEY in .env for Pro/Analyst limits (works out of the box on public endpoints)
uv run python server.py
```

Open `http://127.0.0.1:8765` in your browser.

## How CoinGecko API Is Used

- **Solana Ecosystem Market Data (`/coins/markets?category=solana-ecosystem`):** Fetches top-25 Solana ecosystem tokens by 24h volume, computes `Volume / Market Cap` turnover %, 24h gainers/laggards, and SOL spot price.
- **Solana On-Chain Pool Feeds (`networks/solana/trending_pools` & `new_pools`):** Fetches live DEX pools and scores each pool on liquidity depth (`reserve_in_usd`), `FDV / Liquidity` ratio, 24h buy/sell order flow skew, and pool age (`HEALTHY`, `MODERATE`, `HIGH RISK`).
- **Automated Daily Recap:** Synthesizes a ready-to-publish Markdown report from live CoinGecko snapshots with proper attribution.
- Supports both public endpoints and authenticated `x-cg-pro-api-key` via `COINGECKO_API_KEY` in `.env`.

## How Solana Is Used

- **Mainnet RPC Wallet Inspector (`getBalance`, `getTokenAccountsByOwner`):** Queries live `SOL` and `SPL` token balances for any Solana Mainnet address and prices `SOL` holdings using live CoinGecko spot data.
- **Phantom Wallet Integration:** Supports 1-click `window.solana.connect()` to inspect the connected user wallet directly in the dashboard.

## Screenshots

![Solana Pulse Dashboard Overview](docs/dashboard_overview.png)

![Solana Pulse Live Pools & Ecosystem Tables](docs/dashboard_tables.png)

## Data Attribution

Market and on-chain DEX data is **Powered by CoinGecko API** (`https://www.coingecko.com/en/api`).
