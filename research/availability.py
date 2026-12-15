from advanced import attribution,listed
from markets import equity
s=listed()
print('VALIDATED Cboe',s['stamp'],{k:len(v) for k,v in s['chains'].items()})
print('VALIDATED factors',attribution({'AAPL':equity('AAPL')})['end'])
