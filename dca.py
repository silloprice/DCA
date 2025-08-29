import krakenex
from decimal import Decimal, ROUND_DOWN
import schedule
import time
import csv
from datetime import datetime

# ---- API Setup ----
api = krakenex.API()
api.load_key('kraken.key')  # Two lines: API_KEY, API_SECRET

# ---- Helper: Round Down to Kraken Precision ----
def round_down(value, decimals):
    return value.quantize(Decimal(10) ** -decimals, rounding=ROUND_DOWN)

# ---- Log Transactions ----
def log_trade(timestamp, price, volume, order_type, result):
    with open("btc_dca_log.csv", "a", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([timestamp, price, volume, order_type, result])

# ---- Place Daily Maker-Limit Order ----
def buy_btc_limit(amount_gbp):
    pair = "BTCGBP"

    # Get order book
    book = api.query_public("Depth", {"pair": pair, "count": 5})
    if book.get("error"):
        print(f"Order book error: {book['error']}")
        return

    bid = Decimal(book["result"]["XXBTZGBP"]["bids"][0][0])  # Best bid

    # Get precision info
    pair_info = api.query_public("AssetPairs", {"pair": pair})
    dec_price = pair_info["result"]["XXBTZGBP"]["pair_decimals"]
    dec_volume = pair_info["result"]["XXBTZGBP"]["lot_decimals"]

    # Maker-friendly price — £1 below best bid
    limit_price = bid - Decimal("1.0")
    limit_price = round_down(limit_price, dec_price)

    # BTC volume
    volume = Decimal(amount_gbp) / limit_price
    volume = round_down(volume, dec_volume)

    order = {
        "pair": pair,
        "type": "buy",
        "ordertype": "limit",
        "price": str(limit_price),
        "volume": str(volume),
        "oflags": "post,fciq",  # Maker-only, fee in GBP
        "timeinforce": "GTC"
    }

    print(f"[{datetime.now()}] Placing maker-only limit order: {volume} BTC @ £{limit_price}")
    response = api.query_private("AddOrder", order)

    # If rejected, fallback to market order
    if response.get("error"):
        print(f"Maker order rejected ({response['error']}), placing market order...")
        order["ordertype"] = "market"
        order.pop("price", None)
        order.pop("oflags", None)
        response = api.query_private("AddOrder", order)
        order_type = "Market"
    else:
        order_type = "Limit"

    # Log trade
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_trade(timestamp, limit_price, volume, order_type, response)

    print(f"Order result: {response}")
    return response

# ---- Schedule Daily Buy ----
def schedule_daily_buy(amount_gbp, hour=10, minute=0):
    def job():
        buy_btc_limit(amount_gbp)

    # Set schedule
    schedule.every().day.at(f"{hour:02d}:{minute:02d}").do(job)
    print(f"Scheduled £{amount_gbp} daily BTC buy at {hour:02d}:{minute:02d}")

    # Keep script running
    while True:
        schedule.run_pending()
        time.sleep(30)  # Check every 30s

# ---- Run Daily at 10:00 ----
if __name__ == "__main__":
    schedule_daily_buy(amount_gbp=10, hour=10, minute=0)
