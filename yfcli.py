#!/usr/bin/env python3
"""yfcli - a CLI tool exposing yfinance data as markdown for LLM consumption."""

import sys
import functools
import logging
import warnings
from typing import Any, Optional

import click
import pandas as pd

# Silence yfinance's noisy stdout/stderr prints (HTTP 404 warnings, "possibly delisted")
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

import warnings as _warnings
_warnings.filterwarnings("ignore")

import yfinance as yf


# ---------------------------------------------------------------------------
# Markdown rendering helpers
# ---------------------------------------------------------------------------

def _md_table(headers: list[str], rows: list[list[Any]]) -> str:
    """Render a GitHub-flavored markdown pipe table."""
    if not rows:
        return ""
    def cell(v: Any) -> str:
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return ""
        s = str(v)
        s = s.replace("|", "\\|").replace("\n", " ").strip()
        return s
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        lines.append("| " + " | ".join(cell(c) for c in r) + " |")
    return "\n".join(lines)


def render_heading(ticker: str, title: str) -> str:
    return f"# {ticker} — {title}\n"


def render_empty(ctx_label: str) -> str:
    return f"# ERROR\nNo data returned for {ctx_label}\n"


def render_dict_as_table(d: dict, title: Optional[str] = None, ticker: Optional[str] = None) -> str:
    out = []
    if ticker and title:
        out.append(render_heading(ticker, title))
    elif title:
        out.append(f"# {title}\n")
    if not d:
        out.append(render_empty(ticker or title or "request"))
        return "\n".join(out)
    rows = [[k, v] for k, v in d.items()]
    out.append(_md_table(["Key", "Value"], rows))
    return "\n".join(out)


def render_dataframe(df: pd.DataFrame, title: str, ticker: Optional[str] = None,
                     index_label: Optional[str] = None, max_rows: Optional[int] = None,
                     no_heading: bool = False) -> str:
    out = []
    if not no_heading:
        if ticker:
            out.append(render_heading(ticker, title))
        else:
            out.append(f"# {title}\n")
    if df is None or df.empty:
        if no_heading:
            out.append(render_empty(ticker or title))
        else:
            out.append(render_empty(ticker or title))
        return "\n".join(out)
    df = df.copy()
    if max_rows is not None and len(df) > max_rows:
        df = df.head(max_rows)
    headers = [index_label or df.index.name or "Index"] + [str(c) for c in df.columns]
    rows = []
    for idx, row in df.iterrows():
        rows.append([idx] + list(row.values))
    out.append(_md_table(headers, rows))
    return "\n".join(out)


def render_series(s: pd.Series, title: str, ticker: Optional[str] = None,
                  index_label: str = "Date", value_label: Optional[str] = None) -> str:
    out = []
    if ticker:
        out.append(render_heading(ticker, title))
    else:
        out.append(f"# {title}\n")
    if s is None or s.empty:
        out.append(render_empty(ticker or title))
        return "\n".join(out)
    headers = [index_label, value_label or s.name or "Value"]
    rows = [[idx, v] for idx, v in s.items()]
    out.append(_md_table(headers, rows))
    return "\n".join(out)


def render_list_of_dicts(items: list[dict], title: str, ticker: Optional[str] = None,
                         columns: Optional[list[str]] = None) -> str:
    out = []
    if ticker:
        out.append(render_heading(ticker, title))
    else:
        out.append(f"# {title}\n")
    if not items:
        out.append(render_empty(ticker or title))
        return "\n".join(out)
    cols = columns or list(items[0].keys())
    headers = cols
    rows = []
    for it in items:
        rows.append([_flatten(it.get(c)) for c in cols])
    out.append(_md_table(headers, rows))
    return "\n".join(out)


def _is_empty(d: Any) -> bool:
    if d is None:
        return True
    if isinstance(d, dict):
        if not d:
            return True
        # all values None/NaN/empty string/empty collection -> empty
        return all(_is_empty(v) for v in d.values())
    if isinstance(d, str):
        return d == ""
    try:
        import math
        if isinstance(d, float) and math.isnan(d):
            return True
    except Exception:
        pass
    return False


def _flatten(v: Any, max_len: int = 120) -> str:
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        s = str(v).replace("\n", " ")
    else:
        s = str(v)
    if len(s) > max_len:
        s = s[:max_len - 1] + "…"
    return s


def render_nested_dict(d: dict, title: str, ticker: Optional[str] = None, indent: int = 0) -> str:
    out = []
    if ticker:
        out.append(render_heading(ticker, title))
    else:
        out.append(f"# {title}\n")
    if not d:
        out.append(render_empty(ticker or title))
        return "\n".join(out)
    out.append(_yaml_ish(d, indent))
    return "\n".join(out)


def _yaml_ish(d: Any, indent: int = 0) -> str:
    pad = "  " * indent
    lines = []
    if isinstance(d, dict):
        for k, v in d.items():
            if isinstance(v, dict):
                lines.append(f"{pad}{k}:")
                lines.append(_yaml_ish(v, indent + 1))
            else:
                lines.append(f"{pad}{k}: {_flatten(v)}")
    elif isinstance(d, list):
        for item in d:
            if isinstance(item, dict):
                lines.append(f"{pad}-")
                lines.append(_yaml_ish(item, indent + 1))
            else:
                lines.append(f"{pad}- {_flatten(item)}")
    else:
        lines.append(f"{pad}{_flatten(d)}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Error handling (hybrid)
# ---------------------------------------------------------------------------

def handle_errors(fn):
    """Decorator: transport errors -> stderr + exit 2; empty data -> markdown block + exit 0.
    Suppresses yfinance's stray stdout prints (e.g. 'possibly delisted') by
    redirecting stdout during the wrapped call; our own emit() uses click.echo
    which writes to the real stdout via a saved reference."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        real_stdout = sys.stdout
        captured = []
        try:
            sys.stdout = _CapturingStream(captured)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return fn(*args, **kwargs)
        except (SystemExit, click.ClickException, click.exceptions.UsageError, click.exceptions.Abort):
            raise
        except Exception as e:
            click.echo(f"ERROR: {type(e).__name__}: {e}", err=True)
            sys.exit(2)
        finally:
            sys.stdout = real_stdout
    return wrapper


class _CapturingStream:
    """File-like object that captures writes; click.echo in emit() bypasses sys.stdout,
    so emit() still reaches the terminal. Any stray yfinance print() is captured here."""
    def __init__(self, sink):
        self.sink = sink
    def write(self, s):
        self.sink.append(s)
    def flush(self):
        pass


# ---------------------------------------------------------------------------
# Shared option/argument builders
# ---------------------------------------------------------------------------

def ticker_arg():
    return click.argument("ticker")


_REAL_STDOUT = sys.stdout


def emit(text: str):
    click.echo(text, file=_REAL_STDOUT)


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------

@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(package_name="yfinance", message="%(version)s")
def cli():
    """yfcli - expose yfinance data as markdown for LLM consumption."""


# ---------------------------------------------------------------------------
# Info & metadata
# ---------------------------------------------------------------------------

@cli.command()
@ticker_arg()
@handle_errors
def info(ticker):
    """Ticker info (summary profile, key stats)."""
    t = yf.Ticker(ticker)
    data = t.get_info()
    if _is_empty(data):
        emit(render_empty(ticker))
        return
    emit(render_dict_as_table(data, title="Info", ticker=ticker))


@cli.command(name="fast-info")
@ticker_arg()
@handle_errors
def fast_info(ticker):
    """Lightweight fast info (faster than `info`)."""
    t = yf.Ticker(ticker)
    fi = t.get_fast_info()
    data = {k: getattr(fi, k, None) for k in dir(fi) if not k.startswith("_")}
    data = {k: v for k, v in data.items() if not callable(v)}
    if _is_empty(data):
        emit(render_empty(ticker))
        return
    emit(render_dict_as_table(data, title="Fast Info", ticker=ticker))


# ---------------------------------------------------------------------------
# Price history
# ---------------------------------------------------------------------------

@cli.command()
@ticker_arg()
@click.option("--period", default="1mo", help="Valid: 1d,5d,1mo,3mo,6mo,1y,2y,5y,10y,ytd,max")
@click.option("--interval", default="1d", help="Valid: 1m,2m,5m,15m,30m,60m,90m,1h,1d,5d,1wk,1mo,3mo")
@click.option("--start", default=None, help="Start date YYYY-MM-DD (inclusive)")
@click.option("--end", default=None, help="End date YYYY-MM-DD (exclusive)")
@click.option("--prepost/--no-prepost", default=False, help="Include pre/post market data")
@click.option("--auto-adjust/--no-auto-adjust", default=True, help="Auto-adjust OHLC")
@click.option("--actions/--no-actions", default=True, help="Include dividends/splits")
@click.option("--repair/--no-repair", default=False, help="Attempt price repair")
@click.option("--max-rows", default=None, type=int, help="Cap rows emitted")
@handle_errors
def history(ticker, period, interval, start, end, prepost, auto_adjust, actions, repair, max_rows):
    """OHLCV price history."""
    t = yf.Ticker(ticker)
    if start and end:
        df = t.history(start=start, end=end, interval=interval, prepost=prepost,
                       auto_adjust=auto_adjust, actions=actions, repair=repair)
    else:
        df = t.history(period=period, interval=interval, prepost=prepost,
                       auto_adjust=auto_adjust, actions=actions, repair=repair)
    emit(render_dataframe(df, title=f"History (period={period}, interval={interval})",
                          ticker=ticker, index_label="Date", max_rows=max_rows))


# ---------------------------------------------------------------------------
# Financial statements
# ---------------------------------------------------------------------------

@cli.command()
@ticker_arg()
@click.option("--freq", type=click.Choice(["yearly", "quarterly", "ttm"]),
              default="yearly", help="Frequency")
@handle_errors
def income(ticker, freq):
    """Income statement."""
    t = yf.Ticker(ticker)
    df = t.get_income_stmt(freq=freq, as_dict=False)
    emit(render_dataframe(df, title=f"Income Statement ({freq})", ticker=ticker,
                          index_label="Metric"))


@cli.command()
@ticker_arg()
@click.option("--freq", type=click.Choice(["yearly", "quarterly"]),
              default="yearly", help="Frequency")
@handle_errors
def balance(ticker, freq):
    """Balance sheet."""
    t = yf.Ticker(ticker)
    df = t.get_balance_sheet(freq=freq, as_dict=False)
    emit(render_dataframe(df, title=f"Balance Sheet ({freq})", ticker=ticker,
                          index_label="Metric"))


@cli.command()
@ticker_arg()
@click.option("--freq", type=click.Choice(["yearly", "quarterly", "ttm"]),
              default="yearly", help="Frequency")
@handle_errors
def cashflow(ticker, freq):
    """Cash flow statement."""
    t = yf.Ticker(ticker)
    df = t.get_cashflow(freq=freq, as_dict=False)
    emit(render_dataframe(df, title=f"Cash Flow ({freq})", ticker=ticker,
                          index_label="Metric"))


# ---------------------------------------------------------------------------
# Earnings & analyst
# ---------------------------------------------------------------------------

@cli.command()
@ticker_arg()
@click.option("--freq", type=click.Choice(["yearly", "quarterly"]),
              default="yearly", help="Frequency")
@handle_errors
def earnings(ticker, freq):
    """Earnings (revenue + EPS)."""
    t = yf.Ticker(ticker)
    df = t.get_earnings(freq=freq, as_dict=False)
    emit(render_dataframe(df, title=f"Earnings ({freq})", ticker=ticker, index_label="Metric"))


@cli.command(name="earnings-dates")
@ticker_arg()
@click.option("--limit", default=12, type=int, help="Max dates")
@handle_errors
def earnings_dates(ticker, limit):
    """Upcoming/historical earnings dates."""
    t = yf.Ticker(ticker)
    df = t.get_earnings_dates(limit=limit)
    emit(render_dataframe(df, title="Earnings Dates", ticker=ticker, index_label="Date"))


@cli.command()
@ticker_arg()
@handle_errors
def calendar(ticker):
    """Calendar events, earnings, dividends."""
    t = yf.Ticker(ticker)
    data = t.get_calendar()
    if _is_empty(data):
        emit(render_empty(ticker))
        return
    emit(render_dict_as_table(data, title="Calendar", ticker=ticker))


@cli.command()
@ticker_arg()
@handle_errors
def analyst(ticker):
    """Analyst price targets + recommendations + upgrades/downgrades."""
    t = yf.Ticker(ticker)
    out = [render_heading(ticker, "Analyst")]
    targets = t.get_analyst_price_targets() or {}
    out.append("## Price Targets")
    if targets:
        out.append(_md_table(["Key", "Value"], [[k, v] for k, v in targets.items()]))
    else:
        out.append("_No price target data._")
    recs = t.get_recommendations_summary()
    out.append("\n## Recommendations Summary")
    if recs is not None and not recs.empty:
        headers = [recs.index.name or "Period"] + [str(c) for c in recs.columns]
        rows = [[idx] + list(r.values) for idx, r in recs.iterrows()]
        out.append(_md_table(headers, rows))
    else:
        out.append("_No recommendations._")
    upg = t.get_upgrades_downgrades()
    out.append("\n## Upgrades/Downgrades")
    if upg is not None and not upg.empty:
        headers = [upg.index.name or "Date"] + [str(c) for c in upg.columns]
        rows = [[idx] + list(r.values) for idx, r in upg.iterrows()]
        out.append(_md_table(headers, rows))
    else:
        out.append("_No upgrade/downgrade data._")
    emit("\n".join(out))


# ---------------------------------------------------------------------------
# Holdings & insiders
# ---------------------------------------------------------------------------

@cli.command()
@ticker_arg()
@click.option("--type", "holder_type",
              type=click.Choice(["major", "institutional", "mutualfund"]),
              default="major", help="Holder type")
@handle_errors
def holders(ticker, holder_type):
    """Major/institutional/mutualfund holders."""
    t = yf.Ticker(ticker)
    if holder_type == "institutional":
        df = t.get_institutional_holders()
    elif holder_type == "mutualfund":
        df = t.get_mutualfund_holders()
    else:
        df = t.get_major_holders()
    emit(render_dataframe(df, title=f"Holders ({holder_type})", ticker=ticker,
                          index_label="Holder"))


@cli.command()
@ticker_arg()
@click.option("--type", "insider_type",
              type=click.Choice(["purchases", "transactions", "roster"]),
              default="purchases", help="Insider data type")
@handle_errors
def insiders(ticker, insider_type):
    """Insider purchases/transactions/roster."""
    t = yf.Ticker(ticker)
    if insider_type == "transactions":
        df = t.get_insider_transactions()
    elif insider_type == "roster":
        df = t.get_insider_roster_holders()
    else:
        df = t.get_insider_purchases()
    emit(render_dataframe(df, title=f"Insiders ({insider_type})", ticker=ticker,
                          index_label="Insider"))


# ---------------------------------------------------------------------------
# Corporate actions
# ---------------------------------------------------------------------------

@cli.command()
@ticker_arg()
@handle_errors
def actions(ticker):
    """Combined dividends + splits + capital gains."""
    t = yf.Ticker(ticker)
    df = t.get_actions(period="max")
    emit(render_dataframe(df, title="Actions", ticker=ticker, index_label="Date"))


@cli.command()
@ticker_arg()
@click.option("--period", default="max", help="Lookback period")
@handle_errors
def dividends(ticker, period):
    """Dividends."""
    t = yf.Ticker(ticker)
    s = t.get_dividends(period=period)
    emit(render_series(s, title=f"Dividends ({period})", ticker=ticker, index_label="Date"))


@cli.command()
@ticker_arg()
@click.option("--period", default="max", help="Lookback period")
@handle_errors
def splits(ticker, period):
    """Stock splits."""
    t = yf.Ticker(ticker)
    s = t.get_splits(period=period)
    emit(render_series(s, title=f"Splits ({period})", ticker=ticker, index_label="Date"))


# ---------------------------------------------------------------------------
# News, filings, sustainability
# ---------------------------------------------------------------------------

@cli.command()
@ticker_arg()
@click.option("--count", default=10, type=int, help="Number of news items")
@click.option("--tab", default="news", help="Tab: news, all, press releases")
@handle_errors
def news(ticker, count, tab):
    """News items."""
    t = yf.Ticker(ticker)
    raw = t.get_news(count=count, tab=tab) or []
    items = []
    for r in raw:
        c = r.get("content", r) if isinstance(r, dict) else {}
        items.append({
            "title": c.get("title", ""),
            "publisher": (c.get("provider", {}) or {}).get("displayName", ""),
            "pubDate": c.get("pubDate", ""),
            "url": (c.get("clickThroughUrl", {}) or {}).get("url", ""),
            "summary": c.get("summary", ""),
        })
    cols = ["title", "publisher", "pubDate", "url", "summary"]
    emit(render_list_of_dicts(items, title=f"News (count={count}, tab={tab})",
                              ticker=ticker, columns=cols))


@cli.command()
@ticker_arg()
@handle_errors
def filings(ticker):
    """SEC filings."""
    t = yf.Ticker(ticker)
    data = t.get_sec_filings() or {}
    if not data:
        emit(render_empty(ticker))
        return
    rows_data = data.get("filings", data) if isinstance(data, dict) else data
    if isinstance(rows_data, dict):
        rows_data = rows_data.get("rows", [])
    if not rows_data:
        emit(render_empty(ticker))
        return
    cols = None
    if rows_data and isinstance(rows_data[0], dict):
        cols = list(rows_data[0].keys())
    emit(render_list_of_dicts(rows_data, title="SEC Filings", ticker=ticker, columns=cols))


@cli.command()
@ticker_arg()
@handle_errors
def sustainability(ticker):
    """ESG sustainability data."""
    t = yf.Ticker(ticker)
    df = t.get_sustainability()
    emit(render_dataframe(df, title="Sustainability", ticker=ticker, index_label="ESG"))


# ---------------------------------------------------------------------------
# Funds, sector, industry
# ---------------------------------------------------------------------------

@cli.command()
@ticker_arg()
@handle_errors
def funds(ticker):
    """ETF/mutual fund data (description, top holdings, sector weightings, etc.)."""
    t = yf.Ticker(ticker)
    fd = t.get_funds_data()
    if fd is None:
        emit(render_empty(ticker))
        return
    out = [render_heading(ticker, "Funds Data")]
    desc = fd.description or ""
    out.append(f"**Description:** {desc}\n") if desc else None
    th = fd.top_holdings
    if th is not None and not th.empty:
        out.append("## Top Holdings\n")
        headers = [(th.index.name or "Symbol")] + [str(c) for c in th.columns]
        rows = [[idx] + list(r.values) for idx, r in th.iterrows()]
        out.append(_md_table(headers, rows))
    sw = fd.sector_weightings
    if sw:
        out.append("## Sector Weightings")
        out.append(_md_table(["Sector", "Weight"], [[k, v] for k, v in sw.items()]) + "\n")
    ac = fd.asset_classes
    if ac:
        out.append("## Asset Classes")
        out.append(_md_table(["Class", "Weight"], [[k, v] for k, v in ac.items()]) + "\n")
    br = fd.bond_ratings
    if br:
        out.append("## Bond Ratings")
        out.append(_md_table(["Rating", "Weight"], [[k, v] for k, v in br.items()]))
    emit("\n".join(out))


@cli.command()
@click.argument("key")
@click.option("--region", default="US", help="Yahoo region (ISO 3166-1 alpha-2)")
@handle_errors
def sector(key, region):
    """Sector information (top companies, ETFs, industries)."""
    s = yf.Sector(key, region=region)
    out = [f"# Sector: {key}\n"]
    name = getattr(s, "name", None)
    if name:
        out.append(f"**Name:** {name}\n")
    try:
        ov = s.overview
        if ov:
            out.append("## Overview")
            out.append(_yaml_ish(ov) + "\n")
    except Exception:
        pass
    try:
        tc = s.top_companies
        if tc is not None and not tc.empty:
            out.append("## Top Companies\n")
            out.append(render_dataframe(tc, title="Top Companies", no_heading=True))
    except Exception:
        pass
    try:
        etfs = s.top_etfs
        if etfs:
            out.append("\n## Top ETFs")
            out.append(_md_table(["Symbol", "Name"], list(etfs.items())))
    except Exception:
        pass
    try:
        mfs = s.top_mutual_funds
        if mfs:
            out.append("\n## Top Mutual Funds")
            out.append(_md_table(["Symbol", "Name"], list(mfs.items())))
    except Exception:
        pass
    try:
        inds = s.industries
        if inds is not None and not inds.empty:
            out.append("\n## Industries\n")
            out.append(render_dataframe(inds, title="Industries", no_heading=True))
    except Exception:
        pass
    emit("\n".join(out))


@cli.command()
@click.argument("key")
@click.option("--region", default="US", help="Yahoo region (ISO 3166-1 alpha-2)")
@handle_errors
def industry(key, region):
    """Industry information (top companies, growth/performing companies)."""
    i = yf.Industry(key, region=region)
    out = [f"# Industry: {key}\n"]
    name = getattr(i, "name", None)
    if name:
        out.append(f"**Name:** {name}\n")
    try:
        sn = getattr(i, "sector_name", None)
        if sn:
            out.append(f"**Sector:** {sn}\n")
    except Exception:
        pass
    try:
        ov = i.overview
        if ov:
            out.append("## Overview")
            out.append(_yaml_ish(ov) + "\n")
    except Exception:
        pass
    try:
        tc = i.top_companies
        if tc is not None and not tc.empty:
            out.append("## Top Companies\n")
            out.append(render_dataframe(tc, title="Top Companies", no_heading=True))
    except Exception:
        pass
    try:
        tg = i.top_growth_companies
        if tg is not None and not tg.empty:
            out.append("\n## Top Growth Companies\n")
            out.append(render_dataframe(tg, title="Top Growth Companies", no_heading=True))
    except Exception:
        pass
    try:
        tp = i.top_performing_companies
        if tp is not None and not tp.empty:
            out.append("\n## Top Performing Companies\n")
            out.append(render_dataframe(tp, title="Top Performing Companies", no_heading=True))
    except Exception:
        pass
    emit("\n".join(out))


if __name__ == "__main__":
    cli()