import json
import re
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from flask import Flask, jsonify, render_template

app = Flask(__name__)


@app.route("/")
def index():
    return render_template("index.html")


def calculate_rsi(prices, period=14):
    if len(prices) <= period:
        return None
    window = prices[-period - 1:]
    changes = [b - a for a, b in zip(window, window[1:])]
    movement = sum(abs(change) for change in changes)
    if not movement:
        return None
    return round(100 * sum(max(change, 0) for change in changes) / movement, 2)


def give_recommendation(rsi):
    if rsi is None:
        return "Unavailable"
    if rsi < 30:
        return "Buy (Oversold)"
    if rsi > 70:
        return "Sell (Overbought)"
    return "Hold (Neutral)"


def history(symbol):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol)}?range=1mo&interval=1d"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=9) as response:
        chart = json.load(response)["chart"]
    if not chart.get("result"):
        return {}, []
    result = chart["result"][0]
    meta = result["meta"]
    indicators = result["indicators"]
    prices = indicators["quote"][0]
    adjusted = indicators.get("adjclose", [{}])[0].get("adjclose") or prices["close"]
    sessions = {}
    for stamp, high, low, close, adj in zip(result.get("timestamp", []), prices["high"],
                                            prices["low"], prices["close"], adjusted):
        if None in (high, low, close) or not close:
            continue
        factor = adj / close if adj is not None else 1
        day = datetime.fromtimestamp(stamp + meta.get("gmtoffset", 0), timezone.utc).date().isoformat()
        sessions[day] = dict(date=day, high=high * factor, low=low * factor,
                             average=(high + low) * factor / 2, close=close * factor)
    return meta, list(sessions.values())


@app.route("/api/stock/<symbol>")
def get_stock_data(symbol):
    symbol = symbol.strip().upper()
    if not re.fullmatch(r"[A-Z0-9^][A-Z0-9.^=-]{0,23}", symbol):
        return jsonify(error="Enter a valid ticker symbol."), 400
    try:
        meta, rows = history(symbol)
    except HTTPError as error:
        if error.code == 404:
            return jsonify(error="Ticker not found. Check the symbol."), 404
        return jsonify(error="Market data is temporarily unavailable. Try again shortly."), 503
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return jsonify(error="Could not retrieve prices. Try again shortly."), 503
    if not rows:
        return jsonify(error="No recent prices found for this ticker."), 404
    rsi = calculate_rsi([row["close"] for row in rows])
    previous = None
    for row in rows:
        row["percent_change"] = (row["high"] / previous - 1) * 100 if previous else None
        previous = row["high"]
    response = jsonify(symbol=symbol, name=meta.get("shortName") or symbol,
                       currency=meta.get("currency", ""), exchange=meta.get("exchangeName", ""),
                       rsi=dict(latest_rsi=rsi, recommendation=give_recommendation(rsi)),
                       daily=rows[-7:][::-1], history=rows)
    response.headers["Cache-Control"] = "public, s-maxage=300, stale-while-revalidate=600"
    return response


if __name__ == "__main__":
    app.run()
