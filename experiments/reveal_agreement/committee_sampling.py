#!/usr/bin/env python3
# run from code/
"""Probability that a stake-weighted reporting committee lets Byzantine members reach
the f+1 threshold on their own.

A slot's reporters are N seats drawn with probability proportional to stake (as Ethereum
draws its sync committee, with possible duplicates), so each seat is Byzantine
independently with probability beta, the Byzantine share of stake. The threshold is
f + 1 with f = floor((N - 1) / 3). Reports the binomial tail P[Byzantine seats >= f + 1]
for N in {512, 1000} and beta in {0.15, 0.20, 0.25, 0.30}.

    python3 experiments/reveal_agreement/committee_sampling.py
"""
import json
from scipy.stats import binom

out = {}
for n in (512, 1000):
    f = (n - 1) // 3
    out[str(n)] = dict(threshold=f + 1, tail={str(b): float(binom.sf(f, n, b)) for b in (0.15, 0.20, 0.25, 0.30)})
json.dump(out, open('experiments/reveal_agreement/data/committee_sampling.json', 'w'), indent=1)
print(json.dumps(out, indent=1))
