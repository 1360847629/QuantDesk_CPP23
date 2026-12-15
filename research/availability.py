from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,urlopen
def probe(url):
    try:
        with urlopen(Request(url,headers={'User-Agent':'QuantDesk/2 contact github.com/1360847629/QuantDesk_CPP23'}),timeout=22) as res:
            d=res.read(10000000)
            print('FEED',url,len(d),repr(d[:350]) if not d.startswith(b'PK') else 'zip')
    except Exception as e:
        print('FEED',url,str(e))
with ThreadPoolExecutor(5) as pool:
    list(pool.map(probe,[
      "https://api.marketdata.app/v1/options/chain/AAPL/",
      "https://cdn.cboe.com/api/global/delayed_quotes/options/AAPL.json",
      "https://www.cboe.com/us/options/market_statistics/symbol_data/csv/",
      "https://www.theocc.com/market-data/market-data-reports/series-and-trading-data/series-search",
      "https://www.theocc.com/webapps/series-search?symbol=AAPL",
      "https://marketdata.theocc.com/series-search?symbol=AAPL",
      "https://marketdata.theocc.com/series-search?productType=E&symbol=AAPL",
      "https://chartexchange.com/symbol/nasdaq-aapl/optionchain/",
      "https://www.dolthub.com/api/v1alpha/dolthub/options/master?q=SELECT%20%2A%20FROM%20option_chain%20LIMIT%202",
      "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_5_Factors_2x3_daily_CSV.zip",
      "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_daily_CSV.zip",
    ]))
