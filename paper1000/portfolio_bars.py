"""Daily portfolio data, no brokerage access."""
import time
import json
from stock_bars import prices, STOCKS

SECTORS = "XLK XLF XLE XLI XLY XLP XLU XLV XLB XLRE".split()
FACTORS = "QUAL VLUE MTUM USMV".split()
UNIVERSE = ["SPY","QQQ",*STOCKS,*SECTORS,*FACTORS]

if __name__ == "__main__":
    data = {}
    for symbol in UNIVERSE:
        data[symbol] = prices(symbol)
        time.sleep(1)
    with open("daily_equities.json","w") as f:
        json.dump(data,f)
