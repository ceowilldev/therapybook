# XAUUSD research: regime and playbooks (as of 2026-11-29)

**Read this first.** Every number below comes from a dated secondary source found by web search on 2026-11-29. The sources often disagree with each other, and the disagreements are noted. I did not reach primary feeds (CME, CFTC, Treasury, WGC data portal) from this environment. Treat every figure as **unverified until checked against the primary source at gate G1**. Labels used: **[REPORTED]** = stated by a cited source, **[ESTIMATE]** = my inference, **[SPECULATION]** = a hypothesis with no direct evidence.

## 1. Regime

| Driver | Reading | Source (date) |
|---|---|---|
| Spot price | ~$3,640–3,670 on Nov 29. 15-month low ~$3,425 earlier in the week **[REPORTED]**. Sources differ by about $30 on the same day. | [IFC Markets](https://www.ifcmarkets.com/en/market-data/precious-metals-prices/xauusd), [NowPrice](https://nowprice.io/gold/spot), [FXStreet 2026-11-27](https://www.fxstreet.com/analysis/gold-price-forecast-xau-usd-eyes-weekly-gain-after-hitting-15-month-lows-202611270348) |
| Drawdown from high | Down from about $5,500 to below $3,500 **[REPORTED]**. One piece calls it a "38% collapse". | [Mitrade](https://mitrade.com/au/insights/commodity-analysis/gold-price/gold-price-nears-3700), [Investing.com](https://www.investing.com/analysis/golds-38-collapse-exposes-the-cost-of-higher-interest-rates-200692330) |
| Trend | Below the 21-, 100- and 200-day SMAs, so the bias stays bearish **[REPORTED]**. A close above ~$3,690 could signal a change, with resistance near $3,900. | [FXStreet](https://www.fxstreet.com/analysis/gold-price-forecast-xau-usd-eyes-weekly-gain-after-hitting-15-month-lows-202611270348), [FXEmpire](https://www.fxempire.com/forecasts/article/gold-xau-usd-price-forecast-bullish-reversal-targets-3900-resistance-2-1647958) |
| Real yields | 10y TIPS 2.66% (Nov 9) → 2.88% (Nov 18) → 2.79% (Nov 24) **[REPORTED]** | [FXEmpire](https://www.fxempire.com/forecasts/article/golds-3850-weekly-support-matters-as-real-yields-climb-to-2-86-1644571), [goldsilver.com](https://goldsilver.com/industry-news/article/gold-price-outlook-november-2026/) |
| Fed | Markets price a 25bp **hike** at Dec 8–9: ~97% in one source, 88.5% (FedWatch) in another **[REPORTED, conflicting]**. Hot CPI drove the move to the 15-month low. | [elixirevo briefing 2026-11-29](https://github.com/elixirevo/agentic-blog/releases/tag/post-2026-11-29-crypto-briefing), [cryptoticker](https://cryptoticker.io/en/bitcoin-falls-fed-hike-bets-etf-outflows-stablecoins/), [RoboForex 2026-11-27](https://roboforex.com/beginners/analytics/forex-forecast/gold/xau-usd-gold-forecast-2026-11-27/) |
| USD | Near a 19-month high in mid-November, by one framing **[REPORTED]** | [FXEmpire](https://www.fxempire.com/forecasts/article/hot-u-s-cpi-and-high-real-yields-keep-gold-under-pressure-1643640) |
| Positioning | COT as of Nov 17: managed money net long ~102.9k, non-commercial net long ~166.1k, the lowest since mid-May **[REPORTED; different trader categories, do not combine]** | [FXStreet CFTC 2026-11-23](https://www.fxstreet.com/analysis/cftc-report-defensive-positioning-broadens-across-commodities-202611231300) |
| Central banks | Q3 2026: ~321t, up 42% YoY, of which only 120t was reported and ~201t is a WGC **estimate**. YTD ~675t. **[REPORTED]** | [WGC via SMM](https://news.metal.com/newscontent/104205484-world-gold-council-gold-demand-near-record-levels-central-banks-buy-321-tonnes-etfs-boom), [StoneX](https://stonexbullion.com/en/blog/central-banks-vs-retail-gold-demand/) |
| ETFs | Q3 inflows of 211t (~$31B, a quarterly record). Holdings at a record 4,256t **[REPORTED; these are Q3 figures, and November flows are unknown]**. | [MoneyMetals 2026-11-03](https://www.moneymetals.com/news/2026/11/03/gold-demand-steady-in-q3-supported-by-etfs-and-central-banks-005341) |

**Regime call [ESTIMATE]:** `trending` (down) with `high_vol` episodes. The market is in a macro bear phase driven by rising real yields and a hawkish Fed. Long-term holders (central banks, Q3 ETF buyers) give a structural floor of unknown depth. The Dec 8–9 FOMC is the dominant scheduled catalyst. The system treats it as a **no-new-risk blackout**, not a trade.

## 2. Playbooks (the "finalists")

For a single instrument, "asymmetric setups" means conditional playbooks, not different assets. Each one is compiled into `schemas/xauusd_v1.json`.

### S1: Trend short on failed rallies below the 200-DMA
- **Thesis:** Real yields near 2.8% and a hawkish Fed put a cost on holding a zero-yield asset. Rallies into the 21-day SMA or ~$3,690 fail. Stop $18, target $36.
- **Catalyst (confirmed):** FOMC Dec 8–9 with a hike priced. **Priced in?** Mostly. A ~90%+ priced hike is not news. The surprise risk is a *dovish* hold.
- **Bear case for the short:** CB buying (~321t/qtr, mostly estimated) and record ETF holdings absorb supply. Speculative length is already at a 6-month low, so the short side is crowded **[ESTIMATE]**. A hold instead of a hike would squeeze shorts hard.
- **Invalidation:** Daily close above $3,690 with real yields falling, or the Fed holding on Dec 9.

### S2: Capitulation reversal long
- **Thesis:** A ~38% fall, a 15-month low and "extreme fear" across risk assets. A liquidity sweep below $3,425 that is reclaimed intraday is the asymmetric long. Stop $25, target $60.
- **Catalyst:** **[SPECULATION]** A dovish Fed pivot or a positioning flush. No confirmed upward catalyst exists.
- **Bear case:** Catching a falling knife in a real-yield bear market. The 2013 analogue had no V-bottom.
- **Invalidation:** Acceptance (two closes) below $3,425, or 10y real yields above 2.9%.

### S3: Asia range → London/overlap breakout (direction agnostic)
- **Thesis:** A microstructure pattern. Vol expansion in the London session with order-book follow-through. Stop $12, target $24.
- **Bear case:** It is the most crowded intraday gold pattern, and false breaks are common. At a $12 stop, costs are ~3–5% of the stop **[ESTIMATE]**.
- **Invalidation:** Rolling 60-trade expectancy below zero after costs. The nightly review disables it automatically.

### S4: Post-event fade (CPI/NFP/FOMC + 30–120 min)
- **Thesis:** The first spike overshoots, then spreads normalise and price partially retraces. Stop $20, target $30.
- **Bear case:** In trend regimes the first move often *is* the move. A 1.5:1 payoff needs a >40% hit rate after costs.
- **Invalidation:** The spike is confirmed by a same-direction move in real yields and DXY.

### S5: Yield/dollar divergence
- **Thesis:** Gold has traded inversely to real yields. When gold fails to respond to a clear same-day yield/DXY move, bet on convergence. Stop $20, target $40.
- **Bear case:** The correlation is regime-dependent. CB buying is price-insensitive and broke the yield link in 2022–2024 **[REPORTED in general commentary; not re-verified]**.
- **Invalidation:** Rolling 20-day correlation of gold vs 10y real yields above −0.2.

**Not traded:** FOMC Dec 8–9 ±30 min, CPI/NFP ±30 min (risk layer `event_blackout_min`), and Friday from 19:00 UTC (no new risk). Positions are flattened 60 min before the weekly close because of weekend gap risk.

## 3. Final challenge

- **Organic or incentive-driven edge?** For gold the question becomes: is the floor real (CB demand) or flow-driven (ETF momentum)? Q3 CB buying is two-thirds *estimated*, not reported. The floor may be softer than it looks.
- **Priced in?** The Dec hike is almost fully priced. The edge, if any, is in the reaction, not the event.
- **"Value accrual"** does not apply to a commodity. The equivalent is the **carry cost**: holding gold long at ~2.8% real yields costs money every day. Overnight swap/financing on a CFD is a real cost not yet in `CostModel`. It must be added at G2 for the venue chosen.
- **Costs and slippage:** Modeled at $0.10 slippage per side + $0.02/oz commission + the live spread. Retail CFD spreads on XAUUSD vary widely by broker and widen sharply around events. **Unverified for any specific venue.**
- **No backtest has been run.** These playbooks are hypotheses. Gate G4 (≥4 weeks of paper shadow, ≥100 trades) is the first real evidence.
