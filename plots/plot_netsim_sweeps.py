#!/usr/bin/env python3
"""Figures: network-sim robustness sweeps. Each panel is one figure, drawn at its final
width (half a column) with experiments/common/figstyle.py.
(a) per-slot latency vs block size K (N=500).
(b) per-slot latency vs gossip peers D (N=500, K=150).
Reads data/netsim_sweeps.json, writes figures/netsim_sweep_blocksize.pdf
and figures/netsim_sweep_peers.pdf."""
import json, os, sys
import matplotlib.pyplot as plt
import seaborn as sns

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "experiments", "common"))
import figstyle as fs  # noqa: E402

fs.apply()
d = json.load(open(os.path.join(HERE, "..", "data", "netsim_sweeps.json")))


def panel(rows, xkey, xlabel, out_name, legend_loc):
    x = [r[xkey] for r in rows]
    ms = lambda key: [r.get(key, 0) * 1000 for r in rows]
    fig, ax = plt.subplots(figsize=(fs.SUB_W, 1.45))
    fs.band(ax, x, ms("pos_lat_s"), ms("pos_ci"), fs.POS_C, "Ethereum PoS")
    fs.band(ax, x, ms("p2s_lat_s"), ms("p2s_ci"), fs.P2S_C, "P2S")
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Per-slot latency (ms)")
    ax.set_ylim(0)
    ax.legend(loc=legend_loc, handlelength=1.5)
    sns.despine(ax=ax)
    out = os.path.join(HERE, "..", "figures", out_name)
    fig.savefig(out)
    print("wrote", out)


panel(d["K_sweep"], "K", "Block size $K$ (txs per slot)", "netsim_sweep_blocksize.pdf", "upper left")
panel(d["fanout_sweep"], "fanout", "Gossip peers $D$", "netsim_sweep_peers.pdf", "lower right")
