#!/usr/bin/env python3
# run from code/
"""Honest reveals against one fixed reveal deadline.

netsim.divergence_rate sets each sampled reveal's deadline at 1.4x that reveal's own 90th-
percentile propagation time. A deployment has one deadline for all senders, 1.4x the mean
90th-percentile time (313 ms at N = 1,000, as in certified.py). This script uses the network
model of certified.py (netgraph.apsp, N = 1,000, 371-byte MTs) on its 20 networks and counts,
over every validator as a sender (20,000 reveals), at multipliers 1.4, 1.5, 2.0 and 3.0:
  straddle  the reveal reaches some validators by the deadline and others after it;
  late_max  how many validators it reaches late (median and max over straddling reveals);
  forfeit   it reaches at most f = 333 validators by the deadline, so it cannot gather
            f+1 honest reports and its sender forfeits F_res.

    python3 experiments/reveal_agreement/fixed_deadline.py
"""
import json, os, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'common'))
from netgraph import *  # noqa: F401,F403

N = 1000; f = (N - 1) // 3; MT = 371; NETS = 20; MULTS = (1.4, 1.5, 2.0, 3.0)


def worker(i):
    net = ns.Net(N, seed=104729 * (i + 1) + N); M = apsp(net, MT)
    p90 = np.percentile(M, 90, axis=1).mean(); out = {}
    for m in MULTS:
        D = m * p90; late = (M > D).sum(1)
        out[str(m)] = dict(deadline_s=float(D), late=late.tolist())
    return out


if __name__ == '__main__':
    with Pool(9) as pl:
        res = pl.map(worker, range(NETS))
    rows = {}
    for m in MULTS:
        late = np.concatenate([r[str(m)]['late'] for r in res])
        st_ = late[late > 0]
        rows[str(m)] = dict(reveals=int(len(late)), mean_deadline_s=float(np.mean([r[str(m)]['deadline_s'] for r in res])),
                            straddle=int((late > 0).sum()), straddle_share=float((late > 0).mean()),
                            straddle_ci95=wilson(int((late > 0).sum()), len(late)),
                            late_median=float(np.median(st_)) if len(st_) else 0.0,
                            late_max=int(late.max()), forfeit=int((N - late <= f).sum()))
    json.dump(dict(N=N, f=f, nets=NETS, rows=rows), open('experiments/reveal_agreement/data/fixed_deadline.json', 'w'), indent=1)
    print(json.dumps(rows, indent=1))
