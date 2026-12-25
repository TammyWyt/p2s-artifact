"""What a benign reverting transaction pays under the paper's fee rule.

Eq. (fres) and (total-fee): F_res = phi * g_limit * max(g_base, g_floor) is burned
at S1, and a revealed transaction pays max(F_res, F_base) + F_tip in total, with
F_base = g_used * g_base. A revert therefore pays Ethereum's cost plus
max(0, F_res - F_base). The receipts come from the two 1,000-block windows of
scripts/revert_cost_analysis.py (data/revert_cost_analysis.json, 2026 low fees;
data/revert_cost_highfee.json, May 2022 congestion); that script priced the
reservation additively and without the floor, so the base fee of each transaction
is recovered from its stored F_res = phi * g_limit * g_base.

Run from code/:  python3 experiments/fees/revert_cost.py
"""
import json
import os

import numpy as np

PHI = 0.20
G_FLOOR = 2e-9  # ETH per gas, the paper's g_floor = 2 gwei
WINDOWS = {"2026": "data/revert_cost_analysis.json", "2022": "data/revert_cost_highfee.json"}
OUT = "experiments/fees/data/revert_cost.json"


def window(path):
    d = json.load(open(path))
    phi = d["_meta"]["phi"]
    assert abs(phi - PHI) < 1e-12
    rows = []
    for x in d["reverted_txs"]:
        if not x["is_dex"]:
            continue
        g_base = x["f_res_eth"] / (phi * x["gas_limit"])
        f_res = PHI * x["gas_limit"] * max(g_base, G_FLOOR)
        f_base = x["gas_used"] * g_base
        extra = max(0.0, f_res - f_base)
        rows.append((x["utilization"], g_base, x["cost_today_eth"], extra))
    u, g, today, extra = (np.array(c) for c in zip(*rows))
    price = d["_meta"]["eth_price_usd"]
    pays_more = extra > 0
    return {
        "blocks": d["_meta"]["blocks"],
        "block_range": d["_meta"]["block_range"],
        "eth_price_usd": price,
        "dex_txs": d["counts"]["dex_txs"],
        "dex_reverted": int(len(u)),
        "dex_revert_rate": d["counts"]["dex_revert_rate"],
        "median_base_fee_gwei": float(np.median(g) * 1e9),
        "median_utilization": float(np.median(u)),
        "share_floor_binding": float(np.mean(g < G_FLOOR)),
        "share_pays_more": float(np.mean(pays_more)),
        "share_utilization_below_phi": float(np.mean(u < PHI)),
        "extra_eth": {
            "median_all": float(np.median(extra)),
            "p90_all": float(np.percentile(extra, 90)),
            "max": float(extra.max()),
            "median_of_payers": float(np.median(extra[pays_more])) if pays_more.any() else 0.0,
        },
        "extra_usd": {
            "p90_all": float(np.percentile(extra, 90) * price),
            "max": float(extra.max() * price),
        },
        "extra_over_today": {
            "median_all": float(np.median(extra / today)),
            "p90_all": float(np.percentile(extra / today, 90)),
        },
    }


def main():
    out = {"phi": PHI, "g_floor_gwei": G_FLOOR * 1e9, "windows": {k: window(p) for k, p in WINDOWS.items()}}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
