#!/usr/bin/env python3
# run from code/
"""What the reservation-fee rule does to honest traffic at each benign target u*.

Runs the rule of stuffing_duration.py (slope 0.5, phi floor = 1) over two honest block
sequences: (a) the 999 mainnet blocks with limits as declared (revert_receipts_cache.json),
and (b) gas_margin.py's 100 replayed blocks with every limit at 1.2 x eth_estimateGas.
Reports the peak and final phi as multiples of phi_base and the share of blocks on which
phi sits above its floor, and the per-block path (series) that the figure of
plot_phi_path.py draws.

    python3 experiments/utilization/honest_phi_by_target.py
    python3 experiments/utilization/honest_phi_by_target.py asym

With the argument `asym` it runs the asymmetric rule of adaptive_stuffing.py instead
(phi rises with slope s = 0.5 below u*, falls with slope s_dn = 1/8 above it, floor 1) and
writes honest_phi_by_target_asym.json; its summary matches adaptive_stuffing.json's
'honest' entry, and plot_phi_path.py asym draws it.
"""
import glob, json, sys
sys.path.insert(0, '.')
from scripts.simulation import stuffing_duration as sd

TARGETS = (0.90, 0.60, 0.50, 0.437)
ASYM = 'asym' in sys.argv[1:]
S_UP, S_DN = 0.5, 0.125   # adaptive_stuffing.py


def asym_mult(u, u_star):
    return 1 + S_UP * (u_star - u) / u_star if u < u_star else 1 - S_DN * (u - u_star) / u_star


def path(us, u_star):
    f = peak = 1.0; above = 0; series = []
    for u in us:
        if ASYM:
            f = max(1.0, f * asym_mult(u, u_star))
        else:
            f = sd.next_reservation_fee(f, 1 - u, u_target=1 - u_star, floor=1.0)
        peak = max(peak, f); above += f > 1.0 + 1e-12; series.append(f)
    return dict(peak=peak, end=f, blocks_above_floor=above / len(us), series=series)


c = json.load(open('data/revert_receipts_cache.json'))
ks = sorted((k for k in c if k.isdigit()), key=int)
declared = [sum(t['gas_used'] for t in c[k]['transactions']) / sum(t['gas_limit'] for t in c[k]['transactions'])
            for k in ks if sum(t['gas_limit'] for t in c[k]['transactions'])]
E = {d['n']: d for d in (json.load(open(p)) for p in glob.glob('experiments/utilization/cache/gas_margin_blocks/*.json'))}
tight = [sum(s[1] for s in E[n]['margins']['1.2']['sim']) / sum(E[n]['margins']['1.2']['lim'])
         for n in sorted(E) if E[n]['margins']['1.2']['sim'] is not None]
out = dict(rule='asymmetric' if ASYM else 'symmetric', slope=S_UP if ASYM else sd.MAX_CHANGE,
           slope_down=S_DN if ASYM else sd.MAX_CHANGE, blocks_declared=len(declared), blocks_tight=len(tight),
           u_mean_declared=sum(declared) / len(declared), u_mean_tight=sum(tight) / len(tight),
           targets={str(u): dict(as_declared=path(declared, u), wallet_1_2x=path(tight, u)) for u in TARGETS})
json.dump(out, open('experiments/utilization/data/honest_phi_by_target%s.json' % ('_asym' if ASYM else ''), 'w'), indent=1)
print(json.dumps({u: {k: {a: b for a, b in v.items() if a != 'series'} for k, v in t.items()}
                  for u, t in out['targets'].items()}, indent=1))
