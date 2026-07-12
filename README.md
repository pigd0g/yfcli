# yfcli — Yahoo Finance CLI

A standalone Python command-line tool that wraps the [`yfinance`](https://github.com/ranaroussi/yfinance) library and emits **markdown** to stdout. It is designed for consumption by AI agents (LLM context windows) but works equally well for humans who want quick terminal output.

All data is rendered as GitHub-flavored markdown — pipe tables for DataFrames, key|value tables for dicts, YAML-ish nested bullets for nested objects — so it can be piped directly into an agent's context or read at a glance.

## Features

- **21 subcommands** covering info, price history, financials, earnings, analyst data, holders, insiders, corporate actions, news, filings, ESG, funds, sectors, and industries
- **Markdown-only output** — no JSON/CSV mixing, just markdown to stdout
- **Hybrid error handling** — empty data emits a `# ERROR` markdown block (exit 0); transport errors go to stderr (exit 2)
- **Single-file** — one standalone script (`yfcli.py`), no package structure
- **ASX support** — append `.AX` to Australian tickers (e.g. `CBA.AX`)
- **yfinance noise suppressed** — stray Yahoo warnings and deprecation messages are captured and hidden

## Requirements

- Python 3.10+
- See [`requirements.txt`](requirements.txt) for runtime dependencies:
  - `yfinance` — the underlying library
  - `pandas` — DataFrame handling
  - `click` — CLI framework
  - `lxml` — required by some yfinance scrapers (e.g. `earnings-dates`)

## Installation

```bash
# Clone or copy the files into a directory, then:

# Option A: use the included venv (already configured)
cd ~/yfinance
./env/bin/pip install -r requirements.txt

# Option B: create your own venv
python -m venv env
./env/bin/pip install -r requirements.txt
```

## Quick Start

```bash
# List all commands
./env/bin/python yfcli.py --help

# Get ticker info
./env/bin/python yfcli.py info AAPL

# Download price history
./env/bin/python yfcli.py history AAPL --period 1mo

# Quarterly income statement
./env/bin/python yfcli.py income AAPL --freq quarterly

# ASX stock (append .AX)
./env/bin/python yfcli.py history CBA.AX --period 3mo

# Analyst price targets + recommendations
./env/bin/python yfcli.py analyst AAPL

# ETF fund data
./env/bin/python yfcli.py funds SPY

# Sector information (takes a key, not a ticker)
./env/bin/python yfcli.py sector technology
```

## Commands

| Command           | Args     | Description                                              |
|-------------------|----------|----------------------------------------------------------|
| `info`            | `TICKER` | Full info dict (summary profile, key stats)              |
| `fast-info`       | `TICKER` | Lightweight fast info (faster than `info`)               |
| `history`         | `TICKER` | OHLCV price history with period/interval/start/end flags |
| `income`          | `TICKER` | Income statement (`--freq yearly\|quarterly\|ttm`)       |
| `balance`         | `TICKER` | Balance sheet (`--freq yearly\|quarterly`)               |
| `cashflow`        | `TICKER` | Cash flow statement (`--freq yearly\|quarterly\|ttm`)    |
| `earnings`        | `TICKER` | Earnings revenue + EPS (`--freq yearly\|quarterly`)      |
| `earnings-dates`  | `TICKER` | Upcoming/historical earnings dates (`--limit N`)         |
| `calendar`        | `TICKER` | Calendar events, earnings, dividends                     |
| `analyst`         | `TICKER` | Price targets + recommendations + upgrades/downgrades    |
| `holders`         | `TICKER` | Major/institutional/mutualfund holders (`--type`)        |
| `insiders`        | `TICKER` | Insider purchases/transactions/roster (`--type`)         |
| `actions`         | `TICKER` | Combined dividends + splits + capital gains              |
| `dividends`       | `TICKER` | Dividends series (`--period`)                            |
| `splits`          | `TICKER` | Stock splits series (`--period`)                         |
| `news`            | `TICKER` | News items (`--count N`, `--tab`)                        |
| `filings`         | `TICKER` | SEC filings                                              |
| `sustainability`  | `TICKER` | ESG sustainability data                                  |
| `funds`           | `TICKER` | ETF/mutual fund data (top holdings, sector weightings)   |
| `sector`          | `KEY`    | Sector info (top companies, ETFs, industries)            |
| `industry`        | `KEY`    | Industry info (top/growth/performing companies)          |

Run `./env/bin/python yfcli.py <command> --help` for full flag details on any command.

## ASX Stocks

Yahoo Finance identifies Australian Securities Exchange (ASX) equities by appending **`.AX`** to the ticker symbol. Pass the suffixed symbol to any ticker-based command:

```bash
./env/bin/python yfcli.py info CBA.AX      # Commonwealth Bank
./env/bin/python yfcli.py history BHP.AX   # BHP Group
./env/bin/python yfcli.py dividends CSL.AX # CSL Limited
./env/bin/python yfcli.py funds VAS.AX     # Vanguard Australian Shares ETF
```

**Note:** Some ASX names have sparse fundamentals, sustainability, or analyst data on Yahoo — those commands may return an empty `# ERROR` block. Dual-listed stocks (e.g. BHP) may have richer data under the US/UK listing.

## Output Format

All output is markdown to stdout. Rendering depends on the data type:

| Data type              | Rendered as                                                  |
|------------------------|--------------------------------------------------------------|
| Flat dict (`info`)     | `# TICKER — Title` + `\| Key \| Value \|` table             |
| DataFrame (history)    | Pipe table with index as first column                        |
| Series (dividends)     | `\| Date \| Value \|` table                                  |
| List of dicts (news)   | Pipe table of scalar fields; nested fields truncated         |
| Nested dict (analyst)  | YAML-ish nested bullets under heading                        |

### Error handling

| Situation                              | stdout                          | stderr               | Exit |
|----------------------------------------|---------------------------------|----------------------|------|
| Success with data                      | Markdown                        | —                    | 0    |
| Valid call, no data (empty/None)       | `# ERROR\nNo data returned...`  | —                    | 0    |
| Transport error (network, bad ticker)  | —                               | `ERROR: <Type>: <msg>` | 2  |
| Bad CLI args                           | —                               | Click usage error    | 2    |

## Files

| File              | Description                                            |
|-------------------|--------------------------------------------------------|
| `yfcli.py`        | The CLI tool (standalone script, ~700 lines)           |
| `requirements.txt`| Runtime dependencies                                    |
| `SKILL.md`        | Comprehensive usage guide for AI agents                |

## Limitations

- **No token cap** — outputs can be large (e.g. `history --period max`). Use `--max-rows` on `history` to limit rows, or let the agent truncate.
- **`earnings` is deprecated** upstream by yfinance and frequently returns empty — prefer `income --freq quarterly` and read the `NetIncome`/`DilutedEPS` rows.
- **`sustainability`** is frequently empty for non-US names.
- **`funds`** only returns data for ETFs and mutual funds; ordinary equities return an empty block.
- **`sector`/`industry`** take a lowercase hyphenated key (e.g. `technology`, `semiconductors`), not a ticker.
- **No caching/retries/proxy flags** — yfinance defaults are used.

## License

This tool uses the `yfinance` library, which is not affiliated with Yahoo, Inc. Yahoo Finance API data is intended for personal use only. Refer to Yahoo's terms of use for details on data usage rights.