"""Independent 90-day v3.9.11 observations, without account orders."""
import math
import time
import shadow399


def choose(data,t):
    leader = shadow399.choose(data,t)
    if leader is None:
        return None
    moves = {}
    for k in shadow399.ASSETS:
        prior = data[k][t-7*shadow399.D]
        if not 0 < prior < math.inf:
            raise ValueError("coverage")
        moves[k] = data[k][t]/prior-1
    other = "ETH" if leader=="BTC" else "BTC"
    if moves[leader]>max(0,moves[other]):
        return leader


def run(directory):
    # Offset the initial Coinbase history requests from the reference study.
    time.sleep(10)
    shadow399.run(directory,version="3911",selector=choose)
