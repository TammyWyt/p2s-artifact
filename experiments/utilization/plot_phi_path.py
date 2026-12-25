#!/usr/bin/env python3
# run from code/
"""Figure: the reservation fraction phi on honest blocks under the fee rule, per target u*,
with gas limits as declared on mainnet (999 blocks) and at 1.2 x each sender's estimate
(100 replayed blocks). phi is shown as a multiple of phi_base on a log axis, clipped at 1e6.

Reads experiments/utilization/data/honest_phi_by_target.json (honest_phi_by_target.py) and
writes experiments/utilization/figures/phi_path.pdf at the paper's column width.

    python3 experiments/utilization/plot_phi_path.py
    python3 experiments/utilization/plot_phi_path.py asym   (asymmetric rule: *_asym.json -> phi_path_asym.pdf)
"""
import json, os, sys
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

sys.path.insert(0, 'experiments/common')
import figstyle as fs  # noqa: E402

fs.apply()
SUF = '_asym' if 'asym' in sys.argv[1:] else ''
d = json.load(open('experiments/utilization/data/honest_phi_by_target%s.json' % SUF))
TOP = 1e6
STYLE = {'0.9': (fs.DEEP[3], '-'), '0.6': (fs.DEEP[0], '-'), '0.5': (fs.DEEP[2], '--'), '0.437': (fs.DEEP[7], ':')}
LABEL = {'0.9': '0.90', '0.6': '0.60', '0.5': '0.50', '0.437': '0.437'}

fig, axes = plt.subplots(1, 2, figsize=(fs.COL_W, 1.45), sharey=True)
for ax, key, title in ((axes[0], 'as_declared', 'Limits as declared'),
                       (axes[1], 'wallet_1_2x', r'Limits at 1.2$\times$ estimate')):
    for u, (col, ls) in STYLE.items():
        s = np.minimum(np.array(d['targets'][u][key]['series'], dtype=float), TOP * 10)
        ax.plot(np.arange(1, len(s) + 1), s, color=col, ls=ls, lw=1.1, label=rf'$u^*$ = {LABEL[u]}')
    ax.set_yscale('log')
    ax.set_ylim(0.7, TOP)
    ax.set_xlim(1, len(s))
    ax.set_title(title, pad=3)
    ax.set_xlabel('Block')
    sns.despine(ax=ax)
axes[0].set_ylabel(r'$\varphi\,/\,\varphi_{\mathrm{base}}$')
axes[0].set_yticks([1, 1e2, 1e4, 1e6])
axes[1].legend(loc='upper left', handlelength=1.8, borderaxespad=0.1, labelspacing=0.2)
fig.get_layout_engine().set(wspace=0.02)
os.makedirs('experiments/utilization/figures', exist_ok=True)
fig.savefig('experiments/utilization/figures/phi_path%s.pdf' % SUF)
print('wrote experiments/utilization/figures/phi_path%s.pdf' % SUF)
