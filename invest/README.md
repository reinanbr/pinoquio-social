# investpost

Daily, data-driven **finance & economy videos in English** for Instagram Reels, TikTok, Kwai,
YouTube Shorts and X: market wraps, stock/crypto/commodity charts, currency boards, GDP and
macro comparisons between countries, foreign-investment reports and money lessons.

Every post is rendered from live data into:

* `*_9x16.mp4`: 1080×1920 for Reels, TikTok, Kwai and Shorts (text kept inside each app's safe area)
* `*_1x1.mp4`: 1080×1080 for X
* `cover_*.jpg`: thumbnail frames
* `captions/<platform>.txt`: English caption per platform (length limits, hashtags, source and disclaimer)
* `UPLOAD.md`: an upload checklist, plus `post.json` (manifest with the numbers used)

## Quick start

```bash
pip install -r requirements.txt          # plus ffmpeg on the system
cp investpost.example.yaml investpost.yaml   # set your site and CTA
python -m investpost check               # pings every data source + GPU encoder
python -m investpost preview market-wrap # contact-sheet PNG in seconds (no video)
python -m investpost make market-wrap    # full videos + captions in out/<date>_market-wrap/
python -m investpost auto --count 2      # today's posts from the global rotation
```

## Templates

| id | What it shows | Example |
|---|---|---|
| `market-wrap` | How 10 world indices closed + gold, oil, bitcoin, EUR/USD, US 10Y, dollar index | `-p period=1w` for the weekly recap |
| `movers` | Who's up/down in a group: big tech, commodities, Europe, Asia, Brazil, indices, yields, crypto | `-p universe=commodities -p period=1m` |
| `asset` | One ticker: price chart with high/low, last 30 candles, key stats | `-p symbol=NVDA -p period=1y` |
| `versus` | 2-5 assets indexed to 100, ranking, what $1,000 became | `-p symbols="GC=F;BTC-USD;^GSPC" -p period=5y` |
| `fx-board` | What 1 USD/EUR/GBP buys, strongest/weakest currencies, year chart | `-p base=EUR -p set=emerging` |
| `crypto-board` | Total market cap, BTC dominance, top coins 24h/7d (no stablecoins) | `-p period=7d` |
| `gdp-race` | Bar-chart race of the top economies since 2000, coloured by region | `-p indicator=gdp-pc` |
| `macro-compare` | Rank a country group on growth, inflation, unemployment, debt, FDI… | `-p indicator=inflation -p group=g20` |
| `country-profile` | One economy: GDP, growth history, prices, jobs, FDI, stocks, currency | `-p country=JPN` |
| `fdi-report` | International investment: global FDI trend + top destinations | |
| `money-lesson` | Compound interest, inflation, rule of 72, monthly investing (real data) | `-p lesson=dca -p monthly=100` |

`python -m investpost list` prints every parameter, universe, currency set and country group.

## Daily automation

`auto` picks posts from a **global** weekly rotation: every cycle mixes US, Europe, Asia,
Latin America, Africa and the Middle East, and advances each ISO week so the same weekday
shows something new.

| Day | Posts (most important first) |
|---|---|
| Mon–Fri | `market-wrap`, then the day's feature: Mon FX board · Tue macro comparison · Wed movers · Thu asset deep dive · Fri head-to-head |
| Sat | weekly recap, crypto board (7d), movers |
| Sun | money lesson, then country profile / GDP race / FDI report (alternating) |

```bash
python -m investpost plan --days 7 --count 2   # see what will be rendered
scripts/daily.sh 2                             # what the scheduler runs (logs/YYYY-MM-DD.log)
```

Schedule it with the included systemd user timer (runs 06:30 local time, catches up after sleep):

```bash
mkdir -p ~/.config/systemd/user
sed "s|@RAIZ@|$(cd .. && pwd)|g" ../deploy/investpost.service > ~/.config/systemd/user/investpost.service
cp ../deploy/investpost.timer ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now investpost.timer
```

or with cron: `30 6 * * * invest/scripts/daily.sh 2`.

Re-running the same day skips posts that already exist (`--force` re-renders). One failing data
source never stops the other posts. Outputs and logs older than 14/30 days are cleaned up.

**Render time on this machine** (Celeron N4020, Intel VAAPI): about 70 s per 20 s video per
format, so roughly 2–3 min per post for both formats and 5–6 min for a 2-post day.

## Publishing

Publishing goes through the phone, with the same publisher and autopilot as the other brands
(`eqpost`, in `phyjs`). `pacote` renders one post into `saida/<date>_<slot>/`
(`video.mp4` + `legendas.json`, one caption per network, with a print-style theme that rotates
daily and a music excerpt credited in the caption):

```bash
python3 -m investpost pacote --post market        # today's market post
python3 -m investpost pacote --post feature       # today's feature
phyjs/eq --config invest/publicar.yaml piloto --status
```

`publicar.yaml` holds the `marca` block (posts `market` and `feature`), the schedule
(11:30 and 17:00) and the accounts. **The accounts are still empty and inactive**: once they exist
on the phone, fill `conta` and set `ativo: true`. Until then the autopilot
(`eqpost-marca@invest.timer`, installed by `deploy/instalar.sh` at the project root) does nothing.
`vpn.paises_bloqueados: ["BR"]` keeps it from posting while the phone's internet leaves through
Brazil (English content for an international audience).

## Data sources

| Source | Used for | Terms |
|---|---|---|
| Yahoo Finance chart API | stocks, indices, commodities, FX pairs, yields | unofficial endpoint; Yahoo's terms cover personal use. For a monetised account, consider a licensed feed (e.g. Twelve Data, Finnhub, Polygon) behind `data/market.py` |
| European Central Bank via Frankfurter | currency board reference rates | free, ECB reference rates |
| CoinGecko public API | crypto board | free tier, attribution "Data: CoinGecko" (shown) |
| World Bank API | GDP, growth, inflation, unemployment, FDI, debt, population | CC BY 4.0, attribution shown |

Responses are cached in `.cache/investpost` (TTL per source). If a provider rate-limits (Yahoo
returns HTTP 429 occasionally), the client backs off and falls back to the last cached copy;
crypto and FX also fall back to CoinGecko / ECB.

## Content rules built in

* English everywhere: on-screen text, captions, titles and hashtags; international number and date formats.
* Every video shows the data source and "Not financial advice"; every caption ends with the source
  and an educational-content disclaimer. Projections are labelled as illustrations, historical
  returns carry "past performance does not guarantee future results".
* Gains/losses are never colour-only: each change has ▲/▼ and a +/− sign. The `*-cvd` themes switch
  gains to blue for colour-blind viewers. Indicators where "higher" is not good news (inflation,
  unemployment, debt) use a neutral colour, not green/red.
* Music: a generated ambient bed (no licensing issues), or your own track via `audio:`.

## Layout

```
investpost/
  data/        http cache, Yahoo/ECB/CoinGecko/World Bank clients, curated universes
  render/      cairo canvas, text, charts, finance charts (candles, sparklines, bar race), encoder
  templates/   one file per post type (fetch → story per format → caption)
  publish/     platform specs and caption builder
  cli.py       commands and the daily rotation
tests/smoke.py rotation smoke test: python -m tests.smoke --days 28
scripts/       daily.sh + systemd units
```

Adding a post type: subclass `templates.base.Template` (`fetch`, `story`, `caption`), register it in
`templates/__init__.py`, and add it to `rotation()` in `cli.py` if it should run automatically.
