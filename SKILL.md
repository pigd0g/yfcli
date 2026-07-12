# yfcli — Yahoo Finance CLI for AI Agents

A standalone Python CLI that wraps the `yfinance` library and emits **markdown** to stdout, designed for consumption by an AI agent (LLM context window). All data is rendered as GitHub-flavored markdown tables, key|value tables, or YAML-ish nested bullets depending on the data type.

## Prerequisites

- **Working directory:** `~/yfinance`
- **Python venv:** `./env` (Python 3.14 with `yfinance`, `pandas`, `click`, `lxml`, `rich` preinstalled)
- **Invocation pattern:** always use the venv python explicitly:

  ```bash
  ./env/bin/python yfcli.py <command> [flags]
  ```

- **Discovery:** `./env/bin/python yfcli.py --help` lists all commands; `./env/bin/python yfcli.py <command> --help` shows that command's flags.

## ASX (Australian Securities Exchange) Stocks

Yahoo Finance identifies ASX-listed equities by appending **`.AX`** to the ticker symbol. Pass this suffixed symbol to any ticker-based `yfcli` command exactly as you would a US ticker.

| Company                | ASX ticker | yfcli argument |
|------------------------|-----------|----------------|
| Commonwealth Bank      | CBA       | `CBA.AX`       |
| BHP Group              | BHP       | `BHP.AX`       |
| CSL Limited            | CSL       | `CSL.AX`       |
| Woolworths Group       | WOW       | `WOW.AX`       |
| Vanguard Aus. Shares ETF | VAS     | `VAS.AX`       |

**Example:**

```bash
./env/bin/python yfcli.py history CBA.AX --period 3mo
./env/bin/python yfcli.py info CBA.AX
./env/bin/python yfcli.py dividends CBA.AX
```

**Caveats:**
- Some ASX names have sparse fundamentals, sustainability, or analyst data on Yahoo — those commands may return a `# ERROR / No data returned` block (exit 0).
- Dual-listed stocks (e.g. BHP, which also trades as `BHP` on the LSE and `BHP` on the NYSE) may have richer data under the US/UK listing; prefer the listing with the most liquidity/data for fundamentals.
- ASX ETFs (e.g. `VAS.AX`) work with the `funds` command; ASX equities do not.

## Command Reference

All commands emit markdown to stdout. Ticker commands take a single positional `TICKER`; `sector` and `industry` take a `KEY` (e.g. `technology`, `semiconductors`).

### Info & Metadata

| Command       | Args     | Key flags | Description                                  |
|---------------|----------|-----------|----------------------------------------------|
| `info`        | `TICKER` | —         | Full info dict (summary profile, key stats)  |
| `fast-info`   | `TICKER` | —         | Lightweight fast info (faster than `info`)   |

### Price History

| Command   | Args     | Key flags                                                                 | Description                          |
|-----------|----------|---------------------------------------------------------------------------|--------------------------------------|
| `history` | `TICKER` | `--period` `--interval` `--start` `--end` `--prepost` `--auto-adjust` `--actions` `--repair` `--max-rows` | OHLCV price history |

- `--period`: `1d,5d,1mo,3mo,6mo,1y,2y,5y,10y,ytd,max` (default `1mo` if start/end omitted)
- `--interval`: `1m,2m,5m,15m,30m,60m,90m,1h,1d,5d,1wk,1mo,3mo` (intraday limited to last 60 days)
- `--start`/`--end`: `YYYY-MM-DD` (start inclusive, end exclusive); use instead of `--period` for custom ranges
- `--max-rows N`: cap emitted rows (helps manage context size)

### Financial Statements

| Command    | Args     | Key flags                          | Description        |
|------------|----------|------------------------------------|--------------------|
| `income`   | `TICKER` | `--freq yearly\|quarterly\|ttm`    | Income statement   |
| `balance`  | `TICKER` | `--freq yearly\|quarterly`         | Balance sheet      |
| `cashflow` | `TICKER` | `--freq yearly\|quarterly\|ttm`    | Cash flow statement |

### Earnings & Analyst

| Command         | Args     | Key flags                  | Description                                          |
|-----------------|----------|----------------------------|------------------------------------------------------|
| `earnings`      | `TICKER` | `--freq yearly\|quarterly`  | Earnings (revenue + EPS). ⚠️ deprecated upstream, often empty |
| `earnings-dates`| `TICKER` | `--limit N` (default 12)    | Upcoming/historical earnings dates                   |
| `calendar`      | `TICKER` | —                          | Calendar events, earnings, dividends                |
| `analyst`       | `TICKER` | —                          | Price targets + recommendations summary + upgrades/downgrades |

### Holdings & Insiders

| Command   | Args     | Key flags                                                       | Description                              |
|-----------|----------|-----------------------------------------------------------------|------------------------------------------|
| `holders` | `TICKER` | `--type major\|institutional\|mutualfund` (default `major`)     | Major/institutional/mutualfund holders   |
| `insiders`| `TICKER` | `--type purchases\|transactions\|roster` (default `purchases`) | Insider purchases/transactions/roster    |

### Corporate Actions

| Command    | Args     | Key flags            | Description                                  |
|------------|----------|----------------------|----------------------------------------------|
| `actions`  | `TICKER` | —                    | Combined dividends + splits + capital gains |
| `dividends`| `TICKER` | `--period` (max)     | Dividends series                             |
| `splits`   | `TICKER` | `--period` (max)     | Stock splits series                          |

### News, Filings & ESG

| Command         | Args     | Key flags                                        | Description            |
|-----------------|----------|--------------------------------------------------|------------------------|
| `news`          | `TICKER` | `--count N` (10) `--tab news\|all\|press releases` | News items             |
| `filings`       | `TICKER` | —                                                | SEC filings            |
| `sustainability`| `TICKER` | —                                                | ESG sustainability data |

### Sector, Industry & Funds

| Command    | Args  | Key flags            | Description                                                              |
|------------|-------|----------------------|-------------------------------------------------------------------------|
| `funds`    | `TICKER` | —                  | ETF/mutual fund data (description, top holdings, sector weightings). Ticker must be a fund. |
| `sector`   | `KEY` | `--region US`        | Sector info: top companies, ETFs, mutual funds, industries              |
| `industry` | `KEY` | `--region US`        | Industry info: top companies, growth/performing companies               |

- `sector`/`industry` take a **key**, not a ticker. Examples: `technology`, `healthcare`, `semiconductors`, `banks-regional`. Run `./env/bin/python yfcli.py sector --help` for usage.

## Examples

### US equity basics
```bash
./env/bin/python yfcli.py info AAPL
./env/bin/python yfcli.py history AAPL --period 1mo
./env/bin/python yfcli.py history AAPL --start 2026-01-01 --end 2026-03-31 --interval 1wk
./env/bin/python yfcli.py income AAPL --freq quarterly
./env/bin/python yfcli.py balance AAPL
./env/bin/python yfcli.py cashflow AAPL --freq ttm
```

### ASX equity
```bash
./env/bin/python yfcli.py info CBA.AX
./env/bin/python yfcli.py history CBA.AX --period 3mo
./env/bin/python yfcli.py dividends CBA.AX
./env/bin/python yfcli.py holders CBA.AX --type institutional
```

### Analyst & earnings
```bash
./env/bin/python yfcli.py analyst AAPL
./env/bin/python yfcli.py earnings-dates AAPL --limit 5
./env/bin/python yfcli.py calendar AAPL
```

### News & filings
```bash
./env/bin/python yfcli.py news AAPL --count 5
./env/bin/python yfcli.py filings AAPL
./env/bin/python yfcli.py sustainability AAPL
```

### Funds & sectors
```bash
./env/bin/python yfcli.py funds SPY
./env/bin/python yfcli.py funds VAS.AX
./env/bin/python yfcli.py sector technology
./env/bin/python yfcli.py industry semiconductors
```

## Output Contract

The CLI emits **markdown to stdout** and nothing else to stdout. Rendering rules:

| Data type               | Rendered as                                              |
|-------------------------|----------------------------------------------------------|
| Flat dict (`info`, calendar) | `# TICKER — Title` + `\| Key \| Value \|` table       |
| DataFrame (history, financials, holders) | Pipe table with index as first column          |
| Series (dividends, splits) | `\| Date \| Value \|` table                           |
| List of dicts (news, filings) | Pipe table of scalar fields; nested fields truncated |
| Nested dict (analyst targets, sector overview) | YAML-ish nested bullets under heading       |

### Exit codes & error signals

| Situation                          | stdout                         | stderr            | Exit |
|------------------------------------|--------------------------------|-------------------|------|
| Valid call, data returned          | Markdown                       | —                 | 0    |
| Valid call, **no data** (empty/None) | `# ERROR\nNo data returned for <ticker>` | —          | 0    |
| Transport error (network, bad ticker, yfinance exception) | — | `ERROR: <Type>: <msg>` | 2 |
| Bad CLI args (missing/unknown flag) | — | Click usage error        | 2    |

**For an agent:** treat exit 2 as a hard failure (do not parse stdout); treat a `# ERROR` markdown block on stdout with exit 0 as "the call worked but Yahoo returned nothing".

## Notes & Limitations

- **No token cap.** Outputs can be large (e.g. `history --period max`). The agent is responsible for truncation; use `--max-rows` on `history` to limit rows.
- **`earnings` is deprecated** upstream and frequently returns empty — prefer `income --freq quarterly` and read the `NetIncome` / `DilutedEPS` rows.
- **`sustainability`** is frequently empty for non-US names.
- **`funds`** only returns data for ETFs and mutual funds (e.g. `SPY`, `VAS.AX`); ordinary equities return an empty block.
- **`sector` / `industry`** take a lowercase hyphenated **key** (e.g. `technology`, `consumer-cyclical`, `semiconductors`, `banks-regional`), not a ticker.
- **`news`** fields are flattened from Yahoo's nested `content` object to: `title`, `publisher`, `pubDate`, `url`, `summary`.
- **yfinance noise suppressed:** stray Yahoo warnings (HTTP 404, "possibly delisted", deprecation warnings) are captured and do not appear on stdout.
- **Cache:** yfinance caches timezones/cookies under the user's default cache dir; no CLI flag is exposed for it.
- **No retries/proxy flags** — yfinance defaults are used.

## Quickstart for an agent

1. To discover commands: `./env/bin/python yfcli.py --help`
2. To learn a command's flags: `./env/bin/python yfcli.py <command> --help`
3. For ASX: append `.AX` to the ticker (e.g. `CBA.AX`)
4. Parse the markdown table on stdout; if you see `# ERROR`, the call was valid but empty
5. If the process exits non-zero with a stderr message, the call itself failed (retry or report)