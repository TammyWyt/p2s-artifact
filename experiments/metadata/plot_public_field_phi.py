#!/usr/bin/env python3
# run from code/
"""Figure: net of the public-field attacker against the reservation fraction phi.

Reads experiments/metadata/data/public_field_phi.json (public_field_phi.py) and writes
experiments/metadata/figures/public_field_phi.pdf, drawn at the paper's column width.

    python3 experiments/metadata/plot_public_field_phi.py
"""
import json, os, sys
import matplotlib.pyplot as plt
import seaborn as sns

sys.path.insert(0, 'experiments/common')
import figstyle as fs  # noqa: E402

fs.apply()
d = json.load(open('experiments/metadata/data/public_field_phi.json'))
STYLE = {'one_size': ('One front-run size', fs.DEEP[0], '-'),
         'four_sizes': ('Four sizes, best one opened', fs.DEEP[1], '--')}

fig, ax = plt.subplots(figsize=(fs.COL_W, 1.55))
ax.axhline(0, color=fs.GREY, lw=0.6)
ax.axvline(0.20, color='0.35', lw=0.8, ls=':')
ax.text(0.205, 0.97, r'$\varphi_{\mathrm{base}}$', transform=ax.get_xaxis_transform(), va='top', ha='left', color='0.35')
for name, (label, col, ls) in STYLE.items():
    rows = d['attackers'][name]['rows']
    x = [r['phi'] for r in rows]
    ax.fill_between(x, [r['ci'][0] for r in rows], [r['ci'][1] for r in rows], color=col, alpha=0.18, lw=0)
    ax.plot(x, [r['net'] for r in rows], color=col, ls=ls, label=label)
ax.set_xlim(0, 0.5)
ax.set_yticks([-3, -2, -1, 0, 1])
ax.set_xlabel(r'Reservation fraction $\varphi$')
ax.set_ylabel('Attacker net (ETH)')
ax.legend(loc='lower center', bbox_to_anchor=(0.5, 1.0), ncol=2, handlelength=2.2, borderaxespad=0.2, columnspacing=1.2)
sns.despine(ax=ax)
os.makedirs('experiments/metadata/figures', exist_ok=True)
fig.savefig('experiments/metadata/figures/public_field_phi.pdf')
print('wrote experiments/metadata/figures/public_field_phi.pdf')
