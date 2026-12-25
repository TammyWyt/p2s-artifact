#!/usr/bin/env python3
# run from code/
"""Figure: network and compute time of one slot's message flow, P2S against Ethereum PoS,
Shutter and BEAT-MEV (N = 1,000, K = 150).

Reads experiments/comparison/data/three_way.json (three_way.py) and the report window of
experiments/reveal_agreement/data/report_window.json (2 x report p90 for the 115-byte bitmap),
and writes experiments/comparison/figures/slot_time.pdf at the paper's column width.
Both committee designs are shown with 7 members (Shutter's deployed keyper set); the larger
committees three_way.py sweeps (50 and 100) differ by under 0.01 s.

    python3 experiments/comparison/plot_slot_time.py
"""
import json, os, sys
import matplotlib.pyplot as plt
import seaborn as sns

sys.path.insert(0, 'experiments/common')
import figstyle as fs  # noqa: E402

fs.apply()
tw = json.load(open('experiments/comparison/data/three_way.json'))
win = json.load(open('experiments/reveal_agreement/data/report_window.json'))['bitmap_115B']['window_s']['2.0']
rows = [  # label, gossip, compute, report window
    ('Ethereum PoS', tw['pos']['net_s'], 0.0, 0.0),
    ('Shutter', tw['shutter_C7']['net_s'], tw['shutter_C7']['compute_s'], 0.0),
    ('BEAT-MEV', tw['beat_C7_opt2_parallel']['net_s'], tw['beat_C7_opt2_parallel']['compute_s'], 0.0),
    ('P2S', tw['p2s']['net_s'], 0.0, win),
]
SEG = [('Gossip', fs.DEEP[0]), ('Decryption compute', fs.DEEP[1]), ('Reveal-set reports', fs.DEEP[2])]

fig, ax = plt.subplots(figsize=(fs.COL_W, 1.25), layout='constrained')
for i, (lab, *parts) in enumerate(rows):
    left = 0.0
    for (name, col), v in zip(SEG, parts):
        if v > 0:
            ax.barh(i, v, left=left, height=0.62, color=col, label=name if i == len(rows) - 1 or name == 'Decryption compute' and i == 1 else None)
        left += v
    ax.text(left + 0.02, i, f'{left:.2f} s', va='center', fontsize=7)
ax.set_yticks(range(len(rows)), [r[0] for r in rows])
ax.invert_yaxis()
ax.set_xlim(0, 1.6)
ax.set_xlabel('Network and compute time per slot (s)')
h, l = ax.get_legend_handles_labels()
order = [l.index(n) for n, _ in SEG]
fig.legend([h[k] for k in order], [l[k] for k in order], loc='outside upper center',
           ncol=3, handlelength=1.0, columnspacing=1.0)
ax.tick_params(axis='y', length=0)
sns.despine(ax=ax, left=True)
os.makedirs('experiments/comparison/figures', exist_ok=True)
fig.savefig('experiments/comparison/figures/slot_time.pdf')
print({r[0]: round(sum(r[1:]), 4) for r in rows})
