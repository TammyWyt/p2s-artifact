#!/usr/bin/env python3
# run from code/
"""Propagation of the next slot's S1 when it carries the evidence for E_t, on the 20 networks
of divergence.py (N = 1,000 validators, K = 150 positions).

S1(t+1) carries its own PHTs (77 B each) and the E_t bitmap (19 B), and, as the evidence any
node can check, the openings of the reveals in E_t (371 B each) and signed reports (115 B each)
that give every set bit f+1 signers: f+1 reports when the honest reports agree, at most N.
For each payload we report the time to reach 90% of validators, averaged over proposers (all
sources) and networks, next to an ordinary PoS block of K transactions (374 B each).

    python3 experiments/reveal_agreement/certificate_size.py
"""
import json, os, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'common'))
from netgraph import *
N = 1000; f = (N - 1) // 3; K = 150; NETS = 20
PHT, MT, REP, BITMAP, TX = 77, 371, 115, 19, 374
SIZES = {
    'pos_block': K * TX,
    's1_phts_only': K * PHT + BITMAP,
    's1_with_openings': K * PHT + BITMAP + K * MT,
    's1_with_openings_f1_reports': K * PHT + BITMAP + K * MT + (f + 1) * REP,
    's1_with_openings_N_reports': K * PHT + BITMAP + K * MT + N * REP,
}


def worker(i):
    net = ns.Net(N, seed=104729 * (i + 1) + N)
    return {k: float(np.percentile(apsp(net, b), 90, axis=1).mean()) for k, b in SIZES.items()}


if __name__ == '__main__':
    with Pool(9) as p: res = p.map(worker, range(NETS))
    out = {'N': N, 'f': f, 'K': K, 'nets': NETS, 'sizes_B': SIZES, 'p90_s': {}}
    for k in SIZES:
        v = np.array([r[k] for r in res])
        out['p90_s'][k] = dict(mean=float(v.mean()), min=float(v.min()), max=float(v.max()))
        print(f"{k:32s} {SIZES[k]/1e3:7.1f} kB  p90 {v.mean():.3f} s  [{v.min():.3f}, {v.max():.3f}]")
    os.makedirs('experiments/reveal_agreement/data', exist_ok=True)
    json.dump(out, open('experiments/reveal_agreement/data/certificate_size.json', 'w'), indent=1)
