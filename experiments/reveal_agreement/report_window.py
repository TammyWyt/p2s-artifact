#!/usr/bin/env python3
# run from code/
"""Report window of the set-union rule in milliseconds, on the same 20 networks as divergence.py.

divergence.py sets the window to W = m * p90, where p90 is the mean over sources of the time a
report reaches 90% of validators, and stores only the multiplier m. This script repeats its
network construction call for call (the link jitter is drawn from net.rng in call order) and
records p90, W for each multiplier, and the reveal deadline (1.4 x MT p90), per network.

    python3 experiments/reveal_agreement/report_window.py
"""
import json, os, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'common'))
from netgraph import *
N = 1000; MT = 371; NETS = 20
REPS = {'full_4950B': 150 * 33, 'bitmap_115B': 115}
WM = (1.4, 2.0, 3.0)


def worker(i):
    net = ns.Net(N, seed=104729 * (i + 1) + N)
    M = apsp(net, MT); p90_mt = np.percentile(M, 90, axis=1).mean()
    out = {'reveal_deadline_s': 1.4 * p90_mt}
    for rn, rs in REPS.items():
        dR = apsp(net, rs); out[rn] = float(np.percentile(dR, 90, axis=1).mean())
        for q in (.10, .20, .33):                      # same jitter draws as divergence.py
            for dl in (100, 300, 1000):
                apsp(net, MT, np.zeros(N, bool), dl / 1000); apsp(net, rs, np.zeros(N, bool), dl / 1000)
    return out


if __name__ == '__main__':
    with Pool(9) as p: res = p.map(worker, range(NETS))
    r = {'N': N, 'nets': NETS, 'reveal_deadline_s': float(np.mean([x['reveal_deadline_s'] for x in res]))}
    for rn in REPS:
        p90 = float(np.mean([x[rn] for x in res]))
        r[rn] = {'report_p90_s': p90, 'window_s': {str(m): m * p90 for m in WM},
                 'per_net_p90_s': [x[rn] for x in res]}
    json.dump(r, open('experiments/reveal_agreement/data/report_window.json', 'w'), indent=1)
    print(json.dumps({k: v for k, v in r.items() if k != 'nets'}, default=str)[:600])
