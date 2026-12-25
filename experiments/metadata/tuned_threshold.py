#!/usr/bin/env python3
# run from code/
"""Public-field attacker with a tuned planting threshold, at phi = 0.20.

The attacker of public_field_phi.py plants a bracket set S on a PHT iff
    p * max_j m_hat_j - 2 F_res (|S| - p) > 0,
its estimate of the expected prize net of the reservations it expects to forfeit. Here it
plants only when that margin clears a multiple of the reservation at risk:
    p * max_j m_hat_j > 2 F_res (|S| - p) * theta,
with theta >= 1 chosen on held-out blocks. The forked test blocks of a window (201 in 2023,
200 in 2026) are split by block number into halves; theta is chosen on one half from a grid,
the attacker is scored on the other, and both directions are reported, each with a 95%
bootstrap interval over the scored half's blocks. The best theta in hindsight over all blocks
is reported as an upper bound for any threshold attacker. The open-or-withhold rule after the
reveal is unchanged. No new EVM runs.

    python3 experiments/metadata/tuned_threshold.py
"""
import glob, json, os, sys
import numpy as np

sys.path.insert(0, 'scripts/experiments')
import e13_attack_report as R  # noqa: E402
from e13_multisize import ROOT  # noqa: E402

PHI = 0.20
THETAS = [1, 1.5, 2, 3, 5, 8, 12, 20, 30, 50, 100, 200, 300, 500, 1000, 2000, 5000]
ATTACKERS = {'one_size': ('0.1',), 'four_sizes': ('0.005', '0.01', '0.03', '0.1')}
B = 5000
RNG = np.random.default_rng(29)


def block_theta(rec, phi, S, theta):
    """block_multi of e13_multisize.py with the bet rule scaled by theta (theta = 1 reproduces it)."""
    bf = rec['bf']; F = R.fres(phi, bf)
    o = dict(net=0.0, extracted=0.0, bets=0, opened=0)
    for r in rec['p2s']:
        uniq = {}
        for s in S:
            e = r['by_slip'].get(s)
            if e and e['m_hat'] > 0:
                uniq.setdefault(e['front'], e)
        es = list(uniq.values()); k = len(es)
        if not k:
            continue
        p = r['p']
        if p * max(e['m_hat'] for e in es) <= theta * 2 * F * (k - p):
            continue
        o['bets'] += 1
        best = best_e = None
        if r['correct']:
            for e in es:
                if e['realized_gross'] is None:
                    continue
                v = e['realized_gross'] - 2 * max(F, e['realized_leg_gas'] / 2 * bf / 1e18)
                if best is None or v > best:
                    best, best_e = v, e
        if best is not None and best > -2 * F:
            o['net'] += best - 2 * F * (k - 1); o['opened'] += 1
            if best_e['victim_ok']:
                o['extracted'] += max(best_e['realized_gross'], 0.0)
        else:
            o['net'] -= 2 * F * k
    return o


def ci(v):
    v = np.asarray(v); s = [v[RNG.integers(0, len(v), len(v))].sum() for _ in range(B)]
    return [float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))]


def main():
    out = dict(phi=PHI, thetas=THETAS, windows={})
    for win in ('2023', '2026'):
        recs = sorted((json.load(open(f)) for f in glob.glob(f'{ROOT}/_e13/sim/{win}_h21600/*.json')),
                      key=lambda r: r['n'])
        pos = np.array([sum(max(x['net'], 0.0) for x in r['pos']) for r in recs])
        h = len(recs) // 2; halves = (range(0, h), range(h, len(recs)))
        W = dict(blocks=len(recs), pos_extractable_eth=float(pos.sum()), attackers={})
        for name, S in ATTACKERS.items():
            per = {th: [block_theta(r, PHI, S, th) for r in recs] for th in THETAS}
            net = {th: np.array([x['net'] for x in per[th]]) for th in THETAS}
            ext = {th: np.array([x['extracted'] for x in per[th]]) for th in THETAS}
            A = dict(by_theta=[dict(theta=th, net=float(net[th].sum()), extracted=float(ext[th].sum()),
                                    share=float(ext[th].sum() / pos.sum()),
                                    bets=sum(x['bets'] for x in per[th]),
                                    opened=sum(x['opened'] for x in per[th])) for th in THETAS])
            best = max(THETAS, key=lambda th: net[th].sum())
            A['hindsight'] = dict(theta=best, net=float(net[best].sum()), ci=ci(net[best]),
                                  share=float(ext[best].sum() / pos.sum()))
            folds = []
            for a, b in ((0, 1), (1, 0)):
                tr, te = list(halves[a]), list(halves[b])
                th = max(THETAS, key=lambda t: net[t][tr].sum())
                folds.append(dict(tuned_on=a, theta=th, net=float(net[th][te].sum()), ci=ci(net[th][te]),
                                  extracted=float(ext[th][te].sum()),
                                  share=float(ext[th][te].sum() / pos[te].sum())))
            A['held_out'] = folds
            A['held_out_total'] = dict(net=sum(x['net'] for x in folds),
                                       share=sum(x['extracted'] for x in folds) / float(pos.sum()))
            W['attackers'][name] = A
            print(win, name, 'theta=1', round(net[1].sum(), 3), '| hindsight', best, A['hindsight'],
                  '| held-out', [(x['theta'], round(x['net'], 3), [round(c, 3) for c in x['ci']]) for x in folds],
                  'total', A['held_out_total'])
        out['windows'][win] = W
    os.makedirs('experiments/metadata/data', exist_ok=True)
    json.dump(out, open('experiments/metadata/data/tuned_threshold.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
