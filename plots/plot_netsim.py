#!/usr/bin/env python3
"""Figures: network-environment simulation of P2S vs Ethereum PoS (discrete-event,
GossipSub propagation over a geographic latency matrix). Each panel is one figure,
drawn at its final width (half a column) with experiments/common/figstyle.py.
(a) per-slot latency vs committee size N (95% CI over runs), P2S vs PoS.
(b) per-slot bandwidth, leader-aggregated O(N) vs naive all-to-all O(N^2).
Reads data/netsim_results.json, writes figures/netsim_latency.pdf and
figures/netsim_bandwidth.pdf."""
import json, os, sys
import matplotlib.pyplot as plt
import seaborn as sns

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "experiments", "common"))
import figstyle as fs  # noqa: E402

fs.apply()
d = json.load(open(os.path.join(HERE, "..", "data", "netsim_results.json")))
rows = d["rows"]
N = [r["N"] for r in rows]
ms = lambda key: [r[key] * 1000 for r in rows]

# Figure (a): per-slot latency vs N
fig, ax = plt.subplots(figsize=(fs.SUB_W, 1.45))
fs.band(ax, N, ms("pos_lat_s"), ms("pos_ci"), fs.POS_C, "Ethereum PoS")
fs.band(ax, N, ms("p2s_lat_s"), ms("p2s_ci"), fs.P2S_C, "P2S")
ax.set_xscale("log")
ax.set_xlabel("Committee size $N$")
ax.set_ylabel("Per-slot latency (ms)")
ax.set_ylim(0, 1050)
ax.legend(loc="upper left", handlelength=1.5)
sns.despine(ax=ax)
out = os.path.join(HERE, "..", "figures", "netsim_latency.pdf")
fig.savefig(out)
print("wrote", out)

# Figure (b): per-slot agreement bandwidth vs N
fig, ax = plt.subplots(figsize=(fs.SUB_W, 1.45))
ax.plot(N, [r["agr_mb_naive"] for r in rows], color=fs.GREY, ls="--", label="Naive $O(N^2)$")
ax.plot(N, [r["agr_mb_aggregated"] for r in rows], color=fs.POS_C, ls=":", label="Leader $O(NK)$")
ax.plot(N, [r["agr_mb_bls"] for r in rows], color=fs.P2S_C, label="BLS $O(N)$")
ax.set_xscale("log"); ax.set_yscale("log")
ax.set_xlabel("Committee size $N$")
ax.set_ylabel("Agreement traffic (MB)")
ax.legend(loc="upper left", handlelength=1.5)
sns.despine(ax=ax)
out = os.path.join(HERE, "..", "figures", "netsim_bandwidth.pdf")
fig.savefig(out)
print("wrote", out)
