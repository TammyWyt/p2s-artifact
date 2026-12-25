#!/usr/bin/env python3
# run from code/
"""Tail of the per-slot message flow: how long each gossip phase takes to reach 90%, 99%
and all validators, and how that time is distributed over networks.

Same network model and message sizes as three_way.py (netsim.Net, N = 1,000, K = 150,
77-byte PHTs, 371-byte MTs, 374-byte PoS transactions, 115-byte reports), but 1,000
random networks (seed = 7919 * s + N) instead of 100, and for every network the time at
which a phase reaches a quantile q of validators, for q in {0.9, 0.99, 1.0}.

P2S's flow is S1 gossip, the K concurrent reveals (one MT's propagation plus the ingest of
all K, as in netsim.reveal_phase), and S2 gossip; the reveal-set report is one 115-byte
gossip from a random validator. PoS is one block of K transactions.

    python3 experiments/comparison/tail_latency.py
"""
import json, os, sys
from multiprocessing import Pool
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'common'))
from netgraph import ns  # noqa: E402

N, K, RUNS = 1000, 150, 1000
TX, PHT, MT, REPORT = 374, 77, 371, 115
QS = (0.9, 0.99, 1.0)


def q_times(net, src, size):
    r, _, _ = net.gossip(src, size)
    return [net.pct(r, q) for q in QS]


def one(s):
    net = ns.Net(N, seed=7919 * s + N)
    pos = q_times(net, 0, K * TX)
    b1 = q_times(net, 0, K * PHT)
    mt = q_times(net, 0, MT)
    ingest = ns.serial_s(K * MT)
    rev = [t + ingest for t in mt]
    b2 = q_times(net, 0, K * MT)
    rep = q_times(net, s % N, REPORT)
    p2s = [a + b + c for a, b, c in zip(b1, rev, b2)]
    return dict(pos=pos, s1=b1, reveal=rev, s2=b2, p2s=p2s, report=rep)


def summary(xs):
    xs = np.array(xs)
    return dict(mean=float(xs.mean()), p50=float(np.percentile(xs, 50)), p95=float(np.percentile(xs, 95)),
                p99=float(np.percentile(xs, 99)), max=float(xs.max()))


if __name__ == '__main__':
    with Pool(9) as p:
        R = p.map(one, range(RUNS))
    out = dict(N=N, K=K, runs=RUNS, quantiles=list(QS), phases={})
    for ph in ('pos', 's1', 'reveal', 's2', 'p2s', 'report'):
        out['phases'][ph] = {str(q): summary([r[ph][i] for r in R]) for i, q in enumerate(QS)}
    json.dump(out, open('experiments/comparison/data/tail_latency.json', 'w'), indent=1)
    for ph, v in out['phases'].items():
        print(ph, {q: {k: round(x, 3) for k, x in s.items()} for q, s in v.items()})
