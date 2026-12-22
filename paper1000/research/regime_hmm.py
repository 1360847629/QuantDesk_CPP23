"""Fixed-parameter Gaussian HMM; forward filtering only, no future observations."""
import math

TRANS=((.97,.025,.005),(.015,.97,.015),(.005,.025,.97))
MEANS=(-.35,0.,.35)
SIGMAS=(1.2,.7,1.2)

def probabilities(prices):
    returns=[math.log(b/a) for a,b in zip(prices[:-1],prices[1:])]
    p=[1/3]*3
    variance=1e-6
    for r in returns:
        z=max(-8.,min(8.,r/max(variance**.5,1e-6)))
        q=[sum(p[i]*TRANS[i][j] for i in range(3))*math.exp(-.5*((z-MEANS[j])/SIGMAS[j])**2)/SIGMAS[j] for j in range(3)]
        total=sum(q)
        p=[x/total for x in q]
        variance=.94*variance+.06*r*r
    return tuple(p)
