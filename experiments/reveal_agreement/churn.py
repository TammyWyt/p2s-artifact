#!/usr/bin/env python3
# run from code/
"""Canonical reveal set under offline validators, region-correlated delays, and missed slots.

Same network model, deadline and cut-offs as certified.py with the evidence-carrying rule
('lower': an honest validator attests to S1(t+1) iff L_v is a subset of E_t, where L_v is the
reveals with >= f+1 reports that reached v by 8 s and E_t the proposer's at its build time):
N = 1,000 seats, f = 333, K = 150 honest reveals per slot from random online senders,
reveal deadline 4 s + 1.4 x the reveal p90 of the full network, 115-byte reports sent by every
online holder at the deadline. 20 random networks, 50 slots per setting and network.

Settings
  offline|o   a fraction o of seats is offline for the slot: it neither relays, holds a reveal,
              nor reports (crash faults, counted against f); the proposer is online.
  region|R|Delta  every link into or out of region R carries an extra Delta (one region cut
              off from the rest, as in a regional outage); the proposer is drawn from all nodes.
  missed|Delta    the proposer of slot t+1 is offline, so S1(t+2) declares E_t at 24 s; two
              halves partitioned by Delta, against the same partitions with no missed slot.
Per slot it records whether every online honest validator accepts the honest proposer's E_t,
and, for the reveals that every online validator verified by the deadline, whether all are
in E_t (Proposition 2(2)).

    python3 experiments/reveal_agreement/churn.py
"""
import json, os, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'common'))
from netgraph import *  # noqa: F401,F403
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

N = 1000; f = (N - 1) // 3; K = 150; MT = 371; REP = 115; NETS = 20; SL = 50
REVEAL_START = 4.0; T_LOW = 8.0; T_BUILD = 12.0
OFFLINE = (0.0, 0.1, 0.2, 0.33, 0.5, 0.6)
REGIONS = ('EU', 'NA_E', 'ASIA')
REGION_DELTA = (300, 1000, 2000, 4000, 6000)
MISSED_DELTA = (4000, 6000, 8000, 12000, 16000, 20000)


def apsp2(net, size, alive=None, part=None, delta=0.0):
    """netgraph.apsp with offline nodes removed (no edges into or out of them)."""
    n = net.n; ser = size * 8 / ns.BW_BPS; r = []; c = []; d = []
    for u in range(n):
        for i, v in enumerate(net.peers[u]):
            w = ns.PROC_S + (i + 1) * ser + ns.lat_ms(net.region[u], net.region[v]) / 1000 * (
                1 + net.rng.uniform(-ns.JITTER, ns.JITTER))
            if part is not None and part[u] != part[v]:
                w += delta
            if alive is not None and not (alive[u] and alive[v]):
                continue
            r.append(u); c.append(v); d.append(w)
    return dijkstra(csr_matrix((d, (r, c)), shape=(n, n)), directed=True)


def judge(H, dR, p, cols, lo, bu):
    """H (K x N) holders; dR report arrivals (rows senders), relative to the deadline.
    Returns (every online validator accepts p's E_t, every reveal all online validators
    verified is in E_t)."""
    Hf = H.astype(np.float32)
    L = (Hf @ (dR[:, cols] <= lo).astype(np.float32)) >= f + 1
    inP = (Hf @ (dR[:, p] <= bu).astype(np.float32)) >= f + 1
    accept = bool((~L | inP[:, None]).all())
    timely = H[:, cols].all(1)
    return accept, bool(inP[timely].all()), int(timely.sum())


def worker(i):
    net = ns.Net(N, seed=104729 * (i + 1) + N); R = np.random.default_rng(30_000 + i)
    M0 = apsp(net, MT); D = 1.4 * np.percentile(M0, 90, axis=1).mean()
    dl0 = REVEAL_START + D; lo, bu = T_LOW - dl0, T_BUILD - dl0
    out = []
    for o in OFFLINE:
        for s in range(SL):
            alive = np.ones(N, bool)
            alive[R.choice(N, int(o * N), replace=False)] = False
            on = np.flatnonzero(alive)
            M = apsp2(net, MT, alive); dR = apsp2(net, REP, alive)
            src = R.choice(on, K); H = (M[src] <= D) & alive[None, :]
            p = on[R.integers(len(on))]
            a, t, nt = judge(H, dR, p, on, lo, bu)
            out.append((f'offline|o={o}', a, t, nt))
    for reg in REGIONS:
        part = np.array([x == reg for x in net.region])
        for dl in REGION_DELTA:
            M = apsp2(net, MT, None, part, dl / 1000); dR = apsp2(net, REP, None, part, dl / 1000)
            allv = np.arange(N)
            for s in range(SL):
                src = R.integers(N, size=K); H = M[src] <= D; p = R.integers(N)
                a, t, nt = judge(H, dR, p, allv, lo, bu)
                out.append((f'region|{reg}|Delta={dl}', a, t, nt))
    part = np.zeros(N, bool); part[R.choice(N, N // 2, replace=False)] = True
    for dl in MISSED_DELTA:
        M = apsp2(net, MT, None, part, dl / 1000); dR = apsp2(net, REP, None, part, dl / 1000)
        allv = np.arange(N)
        for s in range(SL):
            src = R.integers(N, size=K); H = M[src] <= D; p = R.integers(N)
            for tag, b in (('normal', bu), ('missed', T_BUILD + 12.0 - dl0)):
                a, t, nt = judge(H, dR, p, allv, lo, b)
                out.append((f'half|{tag}|Delta={dl}', a, t, nt))
    return out


if __name__ == '__main__':
    with Pool(9) as pl:
        res = pl.map(worker, range(NETS))
    A = {}
    for r in res:
        for k, a, t, nt in r:
            e = A.setdefault(k, [0, 0, 0, 0]); e[0] += 1; e[1] += (not a); e[2] += (not t); e[3] += nt
    rows = [dict(setting=k, slots=v[0], cert_fail=v[1] / v[0], cert_ci95=wilson(v[1], v[0]),
                 timely_dropped_slots=v[2], timely_reveals_per_slot=v[3] / v[0]) for k, v in sorted(A.items())]
    json.dump(dict(N=N, f=f, K=K, nets=NETS, slots_per_net=SL, rows=rows),
              open('experiments/reveal_agreement/data/churn.json', 'w'), indent=1)
    for r in rows:
        print(f"{r['setting']:32s} slots={r['slots']:5d} fail={r['cert_fail']:.4f} timely_dropped={r['timely_dropped_slots']} timely/slot={r['timely_reveals_per_slot']:.1f}")
