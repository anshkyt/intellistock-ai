from flask import Flask, render_template, jsonify, request
from datetime import datetime, timedelta
import yfinance as yf
import pandas as pd

app = Flask(__name__)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/stock/<symbol>", methods=["GET"])
def get_stock_data(symbol):
    try:
        stock = yf.Ticker(symbol)
        hist = stock.history(period="1mo", interval="1d")
        
        if hist.empty:
            return jsonify({"error": f"No data found for symbol: {symbol}"}), 404
        
        rsi_value = calculate_rsi(hist['Close'].values)
        if rsi_value is None:
            return jsonify({"error": "Unable to calculate RSI"}), 500
        
        recommendation = give_recommendation(rsi_value)
        
        weekly_data = get_weekly_data(hist)
        
        response_data = {
            "rsi": {
                "latest_rsi": rsi_value,
                "recommendation": recommendation,
            },
            "daily": weekly_data,
        }
        return jsonify(response_data)
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def calculate_rsi(prices, period=14):
    """
    Calculate RSI from price data
    """
    if len(prices) < period + 1:
        return None
    deltas = pd.Series(prices).diff()
    
    gains = deltas.where(deltas > 0, 0)
    losses = -deltas.where(deltas < 0, 0)
    
    avg_gain = gains.rolling(window=period).mean()
    avg_loss = losses.rolling(window=period).mean()
    
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    
    return round(rsi.iloc[-1], 2)

def give_recommendation(rsi):
    """
    Generate trading recommendation based on RSI value
    """
    if rsi < 30:
        return "Buy (Oversold)"
    elif rsi > 70:
        return "Sell (Overbought)"
    return "Hold (Neutral)"

def get_weekly_data(hist):
    """
    Extract last 7 days of stock data
    """
    last_7_days = hist.tail(7)
    
    weekly_data = []
    previous_high = None
    
    for date, row in last_7_days.iterrows():
        high = row['High']
        low = row['Low']
        average = (high + low) / 2
        
        if previous_high is not None:
            percent_change = ((high - previous_high) / previous_high) * 100
        else:
            percent_change = None
        
        weekly_data.append({
            "date": date.strftime("%Y-%m-%d"),
            "high": float(high),
            "low": float(low),
            "average": float(average),
            "percent_change": float(percent_change) if percent_change is not None else None,
        })
        
        previous_high = high
    
    weekly_data.reverse()
    return weekly_data

if __name__ == "__main__":
    app.run(debug=True)