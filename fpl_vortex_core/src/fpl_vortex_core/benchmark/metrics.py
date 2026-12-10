"""Paired metrics on matched outcomes, never imputing missing forecasts."""
import math
import random
from statistics import mean

def mae(pairs):
    return mean(abs(p-y) for p,y in pairs)

def rmse(pairs):
    return math.sqrt(mean((p-y)**2 for p,y in pairs))

def brier(pairs):
    return mean((p-y)**2 for p,y in pairs)

def log_loss(pairs):
    def loss(p,y):
        if not 0 <= p <= 1 or y not in (0,1):
            raise ValueError("Invalid probability/outcome")
        p = min(1-1e-12,max(1e-12,p))
        return -(y*math.log(p)+(1-y)*math.log1p(-p))
    return mean(loss(p,y) for p,y in pairs)

def poisson_deviance(pairs):
    def dev(p,y):
        if not p > 0 or y < 0:
            raise ValueError("Invalid Poisson inputs")
        return 2*(p-y+(y*math.log(y/p) if y else 0))
    return mean(dev(p,y) for p,y in pairs)

def block_ci(blocks, replicates=2000, seed=271828):
    """Each block is a gameweek of paired loss differences (incumbent - candidate)."""
    if len(blocks)<2 or any(not b for b in blocks) or replicates<100:
        raise ValueError("Insufficient paired blocks")
    rng = random.Random(seed)
    n = len(blocks)
    draws = sorted(mean(x for _ in range(n) for x in blocks[rng.randrange(n)]) for _ in range(replicates))
    return draws[int(.025*(replicates-1))], draws[int(.975*(replicates-1))]
