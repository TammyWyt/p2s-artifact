#!/usr/bin/env python3
"""Fee rule applied to the six-order simulations of shuffle_orders.py.

The attacker, bets, and fee rule are those of scripts/experiments/e13_attack_report.py at the
paper's setting (10% slippage assumption, legs of 200k gas, F_res = phi * 200k * max(base fee,
2 gwei)): a bet is placed iff p * m_hat - (1 - p) * 2 F_res > 0; after the victim reveals, the
attacker opens both legs iff that beats withholding them (-2 F_res); opened legs pay
max(F_res, gas used * base fee) each. Three orderings of S2:

  fixed     the legs bracket the victim (order FVB), as in the paper; reproduces e13_attack_report
  shuffle   S2 runs S1's positions in a uniformly random permutation unknown when the legs are
            committed and when they are opened: each of the six orders of F, V, B is equally likely,
            so m_hat and the opened payoff are means over the six orders
  eip8209   EIP-8209's ordering under P2S's fee: the committed front and the victim's reveal run
            in RANDAO order at the top of the block, and the back leg is a plaintext transaction
            after them, so FVB and VFB are equally likely
  eip8209_fee  the same ordering under EIP-8209's own fee: only the front is committed, and
            withholding it burns COMMIT_GAS_RESERVATION = 1M gas at the maximum next base fee
            (bf + bf // 8); opened legs pay their gas at the base fee, with no reservation floor

Every mode uses the classifier of the paper (gas, fee, nonce and sender fields visible), so the
EIP-8209 rows isolate its ordering and fee; its fixed 1M reservation also hides the gas fields,
which this script does not model.

Totals are over the window's test blocks with 95% bootstrap intervals over blocks (seed 13,
1,000 resamples, as public_field_phi.py). `extracted` is the attacker's gross in orders where the
victim's swap succeeds, the measure of value taken behind the residual shares of the paper.
Usage: shuffle_report.py WINDOW"""
import argparse, glob, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, CODE)
from scripts.simulation.constants import GAS_PHT_LARGE as G_PLANT   # 200k, the planter's legs
ROOT = os.path.join(CODE, 'data', 'experiments')
G_FLOOR = 2e9
PHIS = (0.0, 0.1, 0.2, 0.3, 0.5)
ORDERS = {'fixed': ['FVB'], 'shuffle': ['FVB', 'FBV', 'VFB', 'VBF', 'BFV', 'BVF'], 'eip8209': ['FVB', 'VFB'],
          'eip8209_fee': ['FVB', 'VFB']}
COMMIT_GAS_RESERVATION = 1_000_000


def fres(phi, bf):
    return phi * G_PLANT * max(bf, G_FLOOR) / 1e18


def block(rec, phi, mode):
    os_ = ORDERS[mode]
    if mode == 'eip8209_fee':
        return block_8209(rec, os_)
    bf, F = rec['bf'], fres(phi, rec['bf'])
    out = dict(net=0.0, extracted=0.0, bets=0, opened=0)
    for r in rec['rows']:
        m_hat = np.mean([r['est'][o]['gross'] - r['est'][o]['leg_gas'] * bf / 1e18 for o in os_])
        p = r['p']
        if m_hat <= 0 or p * m_hat - (1 - p) * 2 * F <= 0:
            continue
        out['bets'] += 1
        withhold = -2 * F
        if r['real']:
            pay = np.mean([r['real'][o]['gross'] - 2 * max(F, r['real'][o]['leg_gas'] / 2 * bf / 1e18) for o in os_])
            if pay > withhold:
                out['net'] += pay
                out['opened'] += 1
                out['extracted'] += np.mean([max(r['real'][o]['gross'], 0.0) * r['real'][o]['victim_ok'] for o in os_])
                continue
        out['net'] += withhold
    return out


def block_8209(rec, os_):
    bf = rec['bf']
    forfeit = COMMIT_GAS_RESERVATION * (bf + max(bf // 8, 1)) / 1e18
    out = dict(net=0.0, extracted=0.0, bets=0, opened=0)
    for r in rec['rows']:
        m_hat = np.mean([r['est'][o]['gross'] - r['est'][o]['leg_gas'] * bf / 1e18 for o in os_])
        p = r['p']
        if m_hat <= 0 or p * m_hat - (1 - p) * forfeit <= 0:
            continue
        out['bets'] += 1
        if r['real']:
            pay = np.mean([r['real'][o]['gross'] - r['real'][o]['leg_gas'] * bf / 1e18 for o in os_])
            if pay > -forfeit:
                out['net'] += pay
                out['opened'] += 1
                out['extracted'] += np.mean([max(r['real'][o]['gross'], 0.0) * r['real'][o]['victim_ok'] for o in os_])
                continue
        out['net'] -= forfeit
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('win')
    A = ap.parse_args()
    recs = [json.load(open(f)) for f in sorted(glob.glob(f'{ROOT}/_e13/sim/{A.win}_shuffle/*.json'))]
    rng = np.random.default_rng(13)
    idx = [rng.integers(0, len(recs), len(recs)) for _ in range(1000)]
    out = dict(window=A.win, blocks=len(recs), rows=sum(len(r['rows']) for r in recs),
               skipped=sum(sum(r['skipped'].values()) for r in recs), result={})
    for mode in ORDERS:
        for phi in (PHIS if mode != 'eip8209_fee' else (None,)):
            res = [block(r, phi, mode) for r in recs]
            net = np.array([x['net'] for x in res])
            ext = np.array([x['extracted'] for x in res])
            boot = np.array([net[i].sum() for i in idx])
            out['result'][f'{mode}|phi={phi}'] = dict(
                net=float(net.sum()), net_ci=[float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))],
                extracted=float(ext.sum()), bets=sum(x['bets'] for x in res), opened=sum(x['opened'] for x in res))
    os.makedirs(f'{HERE}/data', exist_ok=True)
    json.dump(out, open(f'{HERE}/data/shuffle_{A.win}.json', 'w'), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != 'result'}))
    for k, v in out['result'].items():
        print(k, {a: (round(b, 4) if isinstance(b, float) else [round(c, 3) for c in b] if isinstance(b, list) else b) for a, b in v.items()})


if __name__ == '__main__':
    main()
