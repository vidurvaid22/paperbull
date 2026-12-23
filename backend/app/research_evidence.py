"""Collect bounded, dated evidence from the local prototype's data provider."""

from datetime import date, datetime, timezone
from math import isfinite
import re
from urllib.parse import parse_qsl, urlsplit

from pydantic import BaseModel

from backend.app.market_data import fetch_history


class Evidence(BaseModel):
    id: str
    category: str
    title: str
    url: str
    data: dict
    retrieved_on: str


def _numbers(raw: dict, keys: tuple[str, ...]) -> dict:
    result = {}
    for key in keys:
        try:
            value = float(raw.get(key))
            if isfinite(value):
                result[key] = value
        except (TypeError, ValueError, OverflowError):
            pass
    return result


def _news_date(raw: object) -> date | None:
    try:
        if isinstance(raw, (int, float)):
            return datetime.fromtimestamp(raw, tz=timezone.utc).date()
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).date()
    except (ValueError, TypeError, OSError, OverflowError):
        return None


def _issuer_names(raw: dict) -> list[str]:
    names = []
    for key in ("longName", "shortName"):
        value = raw.get(key)
        if not isinstance(value, str):
            continue
        name = re.sub(r"(?i)(?:[ ,]+(?:incorporated|inc|corp(?:oration)?|ltd|limited|plc|llc|co|company|n\.v\.?|b\.v\.?|s\.a\.?)\.?)$", "", value.strip()).strip()
        if len(name) >= 3 and name not in names:
            names.append(name)
            # "Nebius Group" -> "Nebius", "Example Holdings" -> "Example".
            # Avoid making a generic/very short word an issuer alias.
            alias = re.sub(r"(?i)\s+(?:group|holdings?)$", "", name).strip()
            if len(alias) >= 5 and alias != name and alias not in names:
                names.append(alias)
    return names


def _headline_matches_issuer(title: str, symbol: str, names: list[str]) -> bool:
    """Require an explicit issuer mention; being returned by a ticker feed is not proof."""
    ticker = re.escape(symbol.upper())
    if re.search(r"(?:\$|\b(?:NASDAQ|NYSE|AMEX):\s*)" + ticker + r"(?![A-Za-z0-9])", title):
        return True
    if len(symbol) >= 3 and re.search(r"(?<![A-Za-z0-9])" + ticker + r"(?![A-Za-z0-9])", title):
        return True
    for name in names:
        pattern = r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])"
        # For one-word company names require capitalized spelling, reducing
        # ordinary-word matches (e.g. lowercase "apple").
        if " " in name and re.search(pattern, title, re.IGNORECASE):
            return True
        if re.search(pattern, title) or re.search(r"(?<![A-Za-z0-9])" + re.escape(name.upper()) + r"(?![A-Za-z0-9])", title):
            return True
    return False


def _news_evidence(items: list, today: date, symbol: str, names: list[str]) -> list[Evidence]:
    result = []
    seen = set()
    headline_tokens = []
    for item in items:
        if not isinstance(item, dict):
            continue
        content = item.get("content") or item
        if not isinstance(content, dict):
            continue
        published = _news_date(content.get("pubDate") or content.get("providerPublishTime"))
        if published is None or not 0 <= (today - published).days <= 30:
            continue
        canonical = content.get("canonicalUrl") or content.get("clickThroughUrl") or {}
        url = canonical.get("url") if isinstance(canonical, dict) else canonical
        url = url or content.get("link")
        title = str(content.get("title") or "").strip()
        if not isinstance(url, str) or not title:
            continue
        if not _headline_matches_issuer(title, symbol, names):
            continue
        parsed = urlsplit(url)
        if parsed.scheme not in ("https", "http") or not parsed.hostname:
            continue
        # Ignore tracking parameters and near-identical headlines from syndication.
        query_key = tuple(sorted((k, v) for k, v in parse_qsl(parsed.query)
                                 if not k.lower().startswith("utm_")
                                 and k.lower() not in {"fbclid", "gclid"}))
        url_key = (parsed.hostname.lower(), parsed.path.rstrip("/"), query_key)
        tokens = set(re.findall(r"[a-z0-9]+", title.lower()))
        if url_key in seen or any(
            tokens == previous or (len(tokens | previous) >= 5 and len(tokens & previous) / len(tokens | previous) >= .8)
            for previous in headline_tokens
        ):
            continue
        seen.add(url_key)
        headline_tokens.append(tokens)
        provider = content.get("provider") or {}
        publisher = provider.get("displayName") if isinstance(provider, dict) else str(provider)
        result.append(Evidence(
            id=f"NEWS{len(result)+1}", category="sentiment",
            title=title[:240], url=url, retrieved_on=today.isoformat(),
            data={"published": published.isoformat(), "publisher": publisher or content.get("publisher"),
                  "headline": title[:240], "relevance_basis": "Issuer explicitly named in headline", "summary": str(content.get("summary") or "")[:400]},
        ))
        if len(result) >= 8:
            break
    return result


def collect_evidence(symbol: str, today: date) -> tuple[list[Evidence], list[str]]:
    """A failed source does not become a fabricated neutral value."""
    import yfinance as yf

    ticker = yf.Ticker(symbol)
    base = f"https://finance.yahoo.com/quote/{symbol}"
    sources = []
    gaps = []
    names = []
    try:
        raw = ticker.get_info()
        names = _issuer_names(raw)
        metrics = _numbers(raw, (
            "marketCap", "trailingPE", "forwardPE", "priceToBook", "totalRevenue",
            "revenueGrowth", "profitMargins", "operatingMargins", "totalCash",
            "totalDebt", "freeCashflow", "returnOnEquity", "earningsGrowth", "priceToSalesTrailing12Months",
        ))
        if metrics:
            sources.append(Evidence(id="FUND", category="fundamentals", title=f"{symbol} reported financial metrics",
                                    url=base + "/key-statistics/", retrieved_on=today.isoformat(),
                                    data={"metrics": metrics, "currency": raw.get("financialCurrency"), "industry": raw.get("industry"),
                                          "sector": raw.get("sector"), "market_currency": raw.get("currency"),
                                          "note": "Provider snapshot; individual metric dates may be unavailable."}))
        else:
            gaps.append("No reported fundamental metrics returned by the provider.")
    except Exception:
        gaps.append("Fundamental data provider request failed.")

    try:
        frame = ticker.get_recommendations()
        row = frame.loc[frame["period"] == "0m"]
        if row.empty:
            raise ValueError("Missing current recommendations")
        counts = _numbers(row.iloc[0].to_dict(), ("strongBuy", "buy", "hold", "sell", "strongSell"))
        if len(counts) != 5 or any(value < 0 or not value.is_integer() for value in counts.values()) or sum(counts.values()) < 1:
            raise ValueError("Missing valid analyst count")
        try:
            targets = _numbers(ticker.get_analyst_price_targets(), ("current", "low", "high", "mean", "median"))
        except Exception:
            targets = {}
        sources.append(Evidence(id="ANALYST", category="analysts", title=f"{symbol} analyst consensus",
                                url=base + "/analysis/", retrieved_on=today.isoformat(),
                                data={"period": "0m", "recommendations": counts, "targets": targets,
                                      "note": "Aggregate provider snapshot; individual target dates may be unavailable."}))
    except Exception:
        gaps.append("Current analyst consensus unavailable.")

    candidates = []
    try:
        candidates.extend(ticker.get_news(count=20) or [])
    except Exception:
        pass
    news = _news_evidence(candidates, today, symbol, names)
    if len(news) < 4:
        # Bounded retries using issuer names and ticker. Retain the same date
        # and issuer filters; search association alone is not treated as evidence.
        queries = list(dict.fromkeys([f"{name} stock" for name in names[:2]] + [f"{symbol} stock"]))
        for query in queries:
            try:
                candidates.extend(yf.Search(query, news_count=20, timeout=15).news or [])
            except Exception:
                continue
            news = _news_evidence(candidates, today, symbol, names)
            if len(news) >= 4:
                break
    sources.extend(news)
    if len(news) < 2:
        gaps.append("Fewer than two distinct, recent headlines explicitly naming the issuer after targeted searches.")

    # This is a broad US equity benchmark proxy, not a comprehensive sentiment survey.
    try:
        market = fetch_history("SPY", "1mo")
        if len(market.prices) < 10 or not 0 <= (today - date.fromisoformat(market.prices[-1].date)).days <= 7:
            raise ValueError("Stale or insufficient benchmark")
        first, last = market.prices[0], market.prices[-1]
        sources.append(Evidence(id="MARKET", category="sentiment", title="SPY US equity benchmark",
                                url="https://finance.yahoo.com/quote/SPY/history/", retrieved_on=today.isoformat(),
                                data={"start": first.date, "end": last.date,
                                      "period_return_pct": round((last.close / first.close - 1) * 100, 4),
                                      "note": "Price trend proxy; latest daily bar may be incomplete."}))
    except Exception:
        gaps.append("Broad market benchmark unavailable.")

    return sources, gaps
