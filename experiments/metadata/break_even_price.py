#!/usr/bin/env python3
# run from code/
"""Reservation price per reserved gas at which the public-field attacker stops profiting.

Theorem 2's hypothesis phi_base * g_bar > max_i p_i m_i / g_limit_i compares a price per
reserved gas, phi * max(g_base, g_floor), with the best bundle's expected prize per
reserved gas. This script measures the price side for the attacker of
public_field_phi.py: it replays the same per-block records (2023 and 2026 windows,
forked mainnet blocks, no new EVM runs) with every leg's reservation charged at a flat
price p per reserved gas, F_res = p * G_PLANT, and scans p on a 0.05-gwei grid for the
lowest price at which the attacker's total net is no longer positive.

It also prices what that level would cost an honest 150k-gas swap if it were imposed
through the floor (F_res = phi * g_limit * g_floor with phi * g_floor = p), against the
base fee the swap pays at each window's median base fee.

    python3 experiments/metadata/break_even_price.py
"""
import glob, json, os, sys
import numpy as np

sys.path.insert(0, 'scripts/experiments')
import e13_multisize as M  # noqa: E402
import e13_attack_report as R  # noqa: E402
from e13_multisize import block_multi, ROOT  # noqa: E402

ATTACKERS = {'one_size': ('0.1',), 'four_sizes': ('0.005', '0.01', '0.03', '0.1')}
GRID = [round(0.05 * i, 2) for i in range(0, 1201)]   # 0 to 60 gwei per gas
SWAP_GAS = 150_000


def net_at(recs, S, p_gwei):
    M.fres = lambda phi, bf, floor=True: R.G_PLANT * p_gwei * 1e9 / 1e18
    return sum(block_multi(r, 1.0, S)['net'] for r in recs)


def break_even(recs, S):
    prev = None
    for p in GRID:
        n = net_at(recs, S, p)
        if n <= 0:
            return dict(p_gwei=p, net=n, prev=prev)
        prev = dict(p_gwei=p, net=n)
    return None


out = dict(grid_step_gwei=0.05, leg_gas=R.G_PLANT, windows={})
for win in ('2023', '2026'):
    recs = [json.load(open(f)) for f in sorted(glob.glob(f'{ROOT}/_e13/sim/{win}_h21600/*.json'))]
    bf = float(np.median([r['bf'] for r in recs])) / 1e9
    w = dict(blocks=len(recs), median_base_fee_gwei=bf, attackers={})
    for name, S in ATTACKERS.items():
        be = break_even(recs, S)
        w['attackers'][name] = dict(break_even=be, net_at_zero=net_at(recs, S, 0.0))
        print(win, name, be)
    p = max(a['break_even']['p_gwei'] for a in w['attackers'].values())
    w['max_break_even_gwei'] = p
    w['floor_needed_at_phi_0.2_gwei'] = p / 0.2
    w['swap_reservation_eth'] = SWAP_GAS * p * 1e-9
    w['swap_base_fee_eth'] = SWAP_GAS * bf * 1e-9
    w['swap_ratio'] = p / bf
    out['windows'][win] = w

os.makedirs('experiments/metadata/data', exist_ok=True)
json.dump(out, open('experiments/metadata/data/break_even_price.json', 'w'), indent=1)
print(json.dumps({k: {x: v for x, v in w.items() if x != 'attackers'} for k, w in out['windows'].items()}, indent=1))
