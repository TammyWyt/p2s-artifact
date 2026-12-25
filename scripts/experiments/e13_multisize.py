#!/usr/bin/env python3
"""E13 part 3: a blind attacker that commits several front sizes and reveals only the one that fits.

Reuses the per-block simulation of e13_attack.py (no new EVM runs). For each candidate PHT that run
already sized one bracket per assumed slippage (0.5/1/3/10%) and, when the pool and direction guess
was right, executed each of those brackets against the real victim. A multi-size attacker commits
the brackets of a subset S of those slippages (one front+back pair per size, 200k-gas planter PHTs).
After the victim reveals, it opens the single bracket with the best realized result if that beats
withholding it, and withholds every other committed bracket, forfeiting 2 F_res for each.

Bet rule (ex ante, as in e13_attack_report): commit iff
    p * max_j m_hat_j - 2 F_res * (|S| - p)  > 0
i.e. the expected best prize minus the reservation fees of the |S| - 1 brackets it will withhold
when the guess is right and of all |S| when it is wrong. Fee parameters as in e13_attack_report.

Usage: e13_multisize.py WINDOW TAG"""
import argparse, glob, itertools, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from e13_attack_report import fres, ROOT

SLIPS = ('0.005', '0.01', '0.03', '0.1')
RNG = np.random.default_rng(13)


def block_multi(rec, phi, S):
    bf = rec['bf']
    F = fres(phi, bf)
    o = dict(net=0.0, extracted=0.0, bets=0, hits=0, opened=0, brackets=0)
    for r in rec['p2s']:
        es = [r['by_slip'][s] for s in S if s in r['by_slip'] and r['by_slip'][s]['m_hat'] > 0]
        # the same front size twice is one bracket
        uniq = {}
        for e in es:
            uniq.setdefault(e['front'], e)
        es = list(uniq.values())
        k = len(es)
        if not k:
            continue
        p = r['p']
        if p * max(e['m_hat'] for e in es) - 2 * F * (k - p) <= 0:
            continue
        o['bets'] += 1
        o['brackets'] += k
        best, best_e = None, None
        if r['correct']:
            o['hits'] += 1
            for e in es:
                if e['realized_gross'] is None:
                    continue
                v = e['realized_gross'] - 2 * max(F, e['realized_leg_gas'] / 2 * bf / 1e18)
                if best is None or v > best:
                    best, best_e = v, e
        if best is not None and best > -2 * F:
            o['net'] += best - 2 * F * (k - 1)
            o['opened'] += 1
            if best_e['victim_ok']:
                o['extracted'] += max(best_e['realized_gross'], 0.0)
        else:
            o['net'] -= 2 * F * k
    return o


def boot(vals, B=5000):
    v = np.array(vals)
    s = [v[RNG.integers(0, len(v), len(v))].sum() for _ in range(B)]
    return [float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))], float(np.mean(np.array(s) < 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('win')
    ap.add_argument('tag')
    A = ap.parse_args()
    recs = [json.load(open(f)) for f in sorted(glob.glob(f'{ROOT}/_e13/sim/{A.win}_{A.tag}/*.json'))]
    pos_blk = np.array([sum(max(x['net'], 0.0) for x in r['pos']) for r in recs])
    E_pos = float(pos_blk.sum())
    out = dict(window=A.win, blocks=len(recs), pos_extractable_eth=E_pos, strategies={})
    for n in range(1, 5):
        for S in itertools.combinations(SLIPS, n):
            for phi in (0.0, 0.2):
                per = [block_multi(r, phi, S) for r in recs]
                tot = {k: sum(x[k] for x in per) for k in per[0]}
                ci, pneg = boot([x['net'] for x in per])
                ex = np.array([x['extracted'] for x in per])
                sh = [ex[i].sum() / pos_blk[i].sum() for i in
                      (RNG.integers(0, len(ex), len(ex)) for _ in range(2000))]
                out['strategies'][f"S={'+'.join(S)}|phi={phi}"] = dict(
                    sizes=len(S), **tot, net_ci=ci, p_net_neg=pneg,
                    residual_share=tot['extracted'] / E_pos,
                    residual_share_ci=[float(np.percentile(sh, 2.5)), float(np.percentile(sh, 97.5))])
    json.dump(out, open(f'{ROOT}/e13_multisize_{A.win}_{A.tag}.json', 'w'), indent=1)
    print('blocks', len(recs), 'PoS extractable', round(E_pos, 3))
    for k, v in out['strategies'].items():
        print(f"{k:38s} net {v['net']:+.3f} [{v['net_ci'][0]:+.3f},{v['net_ci'][1]:+.3f}] "
              f"P<0 {v['p_net_neg']:.2f}  share {v['residual_share']*100:.1f}% "
              f"bets {v['bets']} hits {v['hits']} opened {v['opened']} brackets {v['brackets']}")


if __name__ == '__main__':
    main()
