#!/usr/bin/env python3
# run from code/
"""Net of the public-field attacker as a function of the reservation fraction phi.

Replays the per-block records of the end-to-end attack simulation (December 2023 window,
201 mainnet blocks forked with Uniswap V2/V3/V4 executing each victim's real calldata,
data/experiments/_e13/sim/2023_h21600/) under the bet-and-reveal rule of
scripts/experiments/e13_multisize.py, for two attackers:

  one size:   one front-run sized for a 10% slippage bound (the attacker of Section 7.1),
  four sizes: fronts for 0.5/1/3/10% committed together, only the best one opened.

For each phi on a grid it reports the total net over the 201 blocks and a 95% bootstrap
interval over blocks. No new EVM runs.

With WINDOW = 2026 it replays the June 2026 window instead (200 blocks, median base fee
0.21 gwei, so every reservation is charged at the 2 gwei floor) and also sweeps the floor
g_floor at phi = 0.2, reporting net and the attacker's share of the value a content-reading
attacker extracts from the same blocks.

    python3 experiments/metadata/public_field_phi.py [WINDOW]     (default 2023)
"""
import glob, json, os, sys
import numpy as np

sys.path.insert(0, 'scripts/experiments')
import e13_multisize as M  # noqa: E402
import e13_attack_report as R  # noqa: E402
from e13_multisize import block_multi, ROOT  # noqa: E402

WIN = sys.argv[1] if len(sys.argv) > 1 else '2023'
FLOORS = (2, 5, 10, 20, 30, 45)                          # gwei, swept at phi = 0.2

ATTACKERS = {'one_size': ('0.1',), 'four_sizes': ('0.005', '0.01', '0.03', '0.1')}
PHIS = [round(0.025 * i, 3) for i in range(0, 21)]      # 0 to 0.5
B = 5000
RNG = np.random.default_rng(13)

recs = [json.load(open(f)) for f in sorted(glob.glob(f'{ROOT}/_e13/sim/{WIN}_h21600/*.json'))]
idx = [RNG.integers(0, len(recs), len(recs)) for _ in range(B)]   # same resamples for every point
bfs = np.array([r['bf'] for r in recs]) / 1e9
out = dict(window=WIN, blocks=len(recs), median_base_fee_gwei=float(np.median(bfs)), phis=PHIS, attackers={})
for name, S in ATTACKERS.items():
    rows = []
    for phi in PHIS:
        net = np.array([block_multi(r, phi, S)['net'] for r in recs])
        boot = np.array([net[i].sum() for i in idx])
        rows.append(dict(phi=phi, net=float(net.sum()),
                         ci=[float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))]))
    out['attackers'][name] = dict(sizes=list(S), rows=rows)
    print(name, ' '.join(f"{r['phi']}:{r['net']:+.3f}" for r in rows))

if WIN != '2023':
    pos = sum(sum(max(x['net'], 0.0) for x in r['pos']) for r in recs)
    out['pos_extractable_eth'] = pos
    out['floor_sweep_phi_0.2'] = {}
    for fl in FLOORS:
        R.G_FLOOR = fl * 1e9                              # fres reads the module constant
        M.fres = R.fres
        for name, S in ATTACKERS.items():
            per = [block_multi(r, 0.2, S) for r in recs]
            ex = sum(x['extracted'] for x in per)
            out['floor_sweep_phi_0.2'].setdefault(name, []).append(
                dict(floor_gwei=fl, net=sum(x['net'] for x in per), extracted=ex, share=ex / pos))
    print(json.dumps(out['floor_sweep_phi_0.2']))

os.makedirs('experiments/metadata/data', exist_ok=True)
name = 'public_field_phi.json' if WIN == '2023' else f'public_field_phi_{WIN}.json'
json.dump(out, open(f'experiments/metadata/data/{name}', 'w'), indent=1)
