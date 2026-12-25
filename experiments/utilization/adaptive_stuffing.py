#!/usr/bin/env python3
# run from code/
"""Sustained block stuffing against an adaptive stuffer, under the paper's fee model.

The stuffer reserves the whole block in every S1 and chooses, block by block, the fraction
u_t of the reserved gas that it executes in S2. The model is the paper's:

  cost of block t   max(phi_t G max(b_t, g_floor), u_t G b_t) + u_t G tip      (Eq. total-fee)
  base fee          b_{t+1} = b_t (1 + (2 u_t - 1) / 8)                          (EIP-1559, executed gas)
  reservation       phi_{t+1} = max(phi_base, phi_t (1 + s (u* - u_t) / u*))       u_t <  u*
                    phi_{t+1} = max(phi_base, phi_t (1 - s_dn (u_t - u*) / u*))    u_t >= u*

with G the block gas limit of the fee level's window (30M in December 2023, 60M in June 2026,
both read from the block caches), a 1.5 gwei tip, g_floor = 2 gwei, phi_base = 0.20, u* = 0.60, s = 0.5.
The symmetric rule (s_dn = s) is the one an alternating stuffer defeats; the asymmetric
rule (s_dn = 1/8 <= 2u*/9) makes phi_t b_t grow by at least 1 + (2u*-1)/8 per block for
every choice of u_t, which bounds the duration of every adaptive strategy.

Worst case over strategies, for each rule:
  * search: constant u on a 101-point grid and every periodic pattern of period 2 or 3
    over a 21-point grid, simulated exactly;
  * dynamic program (asymmetric rule): the minimum cost of holding n blocks over a
    201-point grid of u at every block, V_n(phi) = min_u [max(phi, u) + beta(u) V_{n-1}(phi')],
    exact for the model without the tip and the floor (both only raise the stuffer's
    cost from the 2023 starting fee, so the program's durations are upper bounds); its
    optimal policy is then replayed exactly with the tip and the floor.

Also reports Ethereum (every block executed in full) and a flat phi, the analytic bound,
both fee levels (2023 median 45.04 gwei, 2026 window median 0.21 gwei), the worst case at
the lower targets u* = 0.50 and 0.437 (where the bound fails), the honest phi path under the
asymmetric rule, and the paper's figure of duration against budget.

    python3 experiments/utilization/adaptive_stuffing.py
"""
import glob, json, math, os, sys
import numpy as np
np.seterr(over='ignore')                # exhausted patterns overflow harmlessly

sys.path.insert(0, '.')
from scripts.simulation.environment import median_base_fee  # noqa: E402

G, TIP, FLOOR = 30e6, 1.5, 2.0          # gas, gwei, gwei; G is reset per fee level in main()
G_BY_LEVEL = {'2023': 30e6, '2026': 60e6}   # median block gas limit: ethereum_blocks_cache.json, revert_receipts_cache.json
PHI0, USTAR, S_UP, S_DN = 0.20, 0.60, 0.5, 0.125
GWEI = 1e-9
BUDGETS = [float(x) for x in np.logspace(0, 3, 25)]
B2026 = 0.21043744450000001           # median base fee of the June 2026 window (public_field_phi_2026.json)


def phi_mult(u, s_dn, ustar=USTAR, s_up=S_UP):
    u = np.asarray(u, dtype=float)
    return np.where(u < ustar, 1 + s_up * (ustar - u) / ustar, 1 - s_dn * (u - ustar) / ustar)


def beta(u):
    return 1 + (2 * np.asarray(u, dtype=float) - 1) / 8


def held_counts(patterns, regime, b0, s_dn=S_DN, ustar=USTAR, nmax=2_000_000):
    """Blocks held by each periodic pattern (rows of `patterns`) at every budget in BUDGETS:
    the number of blocks whose cumulative cost stays within the budget."""
    P = np.asarray(patterns, dtype=float)
    k, per = P.shape
    W = np.array(BUDGETS)
    b = np.full(k, b0); phi = np.full(k, PHI0); spent = np.zeros(k)
    counts = np.zeros((k, len(W)), dtype=np.int64)
    for t in range(nmax):
        u = P[:, t % per]
        if regime == 'ethereum':
            c = (b + TIP) * G * GWEI
        else:
            c = (np.maximum(phi * G * np.maximum(b, FLOOR), u * G * b) + u * G * TIP) * GWEI
        spent = spent + c
        ok = spent[:, None] <= W[None, :]
        if not ok.any():
            break
        counts += ok
        b = b * (9 / 8 if regime == 'ethereum' else beta(u))   # Ethereum executes every block in full
        if regime == 'dynamic':
            phi = np.maximum(PHI0, phi * phi_mult(u, s_dn, ustar))
    return counts


def search(regime, b0, s_dn=S_DN, ustar=USTAR, period=3):
    """Worst case over constant u (101 points) and, up to `period`, periodic patterns over
    21 points. Ethereum has no choice; a flat phi gains nothing from varying u."""
    grid101 = np.round(np.linspace(0, 1, 101), 2)
    grid21 = np.round(np.linspace(0, 1, 21), 2)
    groups = [[[u] for u in grid101]]
    if regime == 'dynamic' and period >= 2:
        groups.append([[a, c] for a in grid21 for c in grid21])
    if regime == 'dynamic' and period >= 3:
        groups.append([[a, c, d] for a in grid21 for c in grid21 for d in grid21])
    best = {w: (0, None) for w in BUDGETS}
    for group in groups:
        cnt = held_counts(group, regime, b0, s_dn, ustar)
        for j, w in enumerate(BUDGETS):
            i = int(cnt[:, j].argmax())
            if cnt[i, j] > best[w][0]:
                best[w] = (int(cnt[i, j]), [float(v) for v in group[i]])
    return best


def dp_policy(n_max, s_dn=S_DN, ustar=USTAR, lo=math.log(PHI0), span=10.0, step=1e-3, nu=201):
    """V_n(phi) in units of G * b (no tip, no floor) on a log-phi grid; returns V and policy."""
    x = lo + np.arange(int(span / step) + 1) * step          # log phi
    phi = np.exp(x)
    us = np.linspace(0, 1, nu)
    m = phi_mult(us, s_dn, ustar); bt = beta(us)
    # destination log phi for every (u, phi), clamped at the floor and the top of the grid
    dest = np.clip(np.log(np.maximum(PHI0, phi[None, :] * m[:, None])), x[0], x[-1])
    pos = (dest - x[0]) / step
    i0 = np.floor(pos).astype(int); i1 = np.minimum(i0 + 1, len(x) - 1); w = pos - i0
    stage = np.maximum(phi[None, :], us[:, None])           # per-block cost / (G b)
    V = np.zeros(len(x)); Vs = [V]; pol = []
    for _ in range(n_max):
        nxt = (1 - w) * V[i0] + w * V[i1]
        tot = stage + bt[:, None] * nxt
        a = tot.argmin(axis=0)
        V = tot[a, np.arange(len(x))]
        Vs.append(V); pol.append(a)
    return x, us, Vs, pol


def replay(x, us, pol, n, b0, s_dn=S_DN, ustar=USTAR):
    """Play the program's n-block policy exactly, with tip and floor; return cumulative cost."""
    b, phi, spent, out = b0, PHI0, 0.0, []
    for k in range(n):
        a = pol[n - 1 - k]
        i = int(round((math.log(phi) - x[0]) / (x[1] - x[0])))
        u = us[a[min(max(i, 0), len(x) - 1)]]
        spent += (max(phi * G * max(b, FLOOR), u * G * b) + u * G * TIP) * GWEI
        out.append(spent)
        b *= float(beta(u)); phi = max(PHI0, phi * float(phi_mult(u, s_dn, ustar)))
    return out


def bound(w, b0, ustar=USTAR):
    g = 1 + (2 * ustar - 1) / 8
    return math.log(1 + (g - 1) * w / (PHI0 * G * b0 * GWEI)) / math.log(g)


def honest_paths():
    """phi / phi_base over honest blocks under the asymmetric rule (inputs of honest_phi_by_target.py)."""
    def path(us, ustar):
        f = peak = 1.0; above = 0
        for u in us:
            f = max(1.0, f * float(phi_mult(u, S_DN, ustar)))
            peak = max(peak, f); above += f > 1 + 1e-12
        return dict(peak=peak, end=f, blocks_above_floor=above / len(us))
    c = json.load(open('data/revert_receipts_cache.json'))
    ks = sorted((k for k in c if k.isdigit()), key=int)
    declared = [sum(t['gas_used'] for t in c[k]['transactions']) / sum(t['gas_limit'] for t in c[k]['transactions'])
                for k in ks if sum(t['gas_limit'] for t in c[k]['transactions'])]
    E = {d['n']: d for d in (json.load(open(p)) for p in
                             glob.glob('experiments/utilization/cache/gas_margin_blocks/*.json'))}
    tight = [sum(s[1] for s in E[n]['margins']['1.2']['sim']) / sum(E[n]['margins']['1.2']['lim'])
             for n in sorted(E) if E[n]['margins']['1.2']['sim'] is not None]
    return {str(u): dict(as_declared=path(declared, u), wallet_1_2x=path(tight, u))
            for u in (0.90, 0.60, 0.50, 0.437)}


def main():
    global G
    b23 = median_base_fee()
    out = dict(model=dict(G=G_BY_LEVEL, tip_gwei=TIP, floor_gwei=FLOOR, phi_base=PHI0, u_star=USTAR,
                          s=S_UP, s_dn=S_DN, base_fee_2023_gwei=b23, base_fee_2026_gwei=B2026),
               budgets_eth=BUDGETS)
    for tag, b0 in (('2023', b23), ('2026', B2026)):
        G = G_BY_LEVEL[tag]
        res = {'G': G}
        print(tag, 'searching', flush=True)
        eth = search('ethereum', b0)
        flat = search('flat', b0)
        sym = search('dynamic', b0, s_dn=S_UP, period=2)
        asym = search('dynamic', b0)
        res['ethereum'] = [eth[w][0] for w in BUDGETS]
        res['flat'] = [flat[w][0] for w in BUDGETS]
        res['symmetric_search'] = [sym[w][0] for w in BUDGETS]
        res['symmetric_worst_pattern_1000'] = sym[BUDGETS[-1]][1]
        res['asymmetric_search'] = [asym[w][0] for w in BUDGETS]
        res['asymmetric_worst_pattern_1000'] = asym[BUDGETS[-1]][1]
        res['bound'] = [bound(w, b0) for w in BUDGETS]
        res['single_slot_prize_deterred_eth'] = PHI0 * G * max(b0, FLOOR) * GWEI   # phi_base g_block g-bar (Prop. 6)
        if tag == '2023':
            n_max = int(max(res['bound'])) + 2
            x, us, Vs, pol = dp_policy(n_max)
            c_min = [Vs[n][0] * G * b0 * GWEI for n in range(n_max + 1)]
            res['dp_upper'] = [max(n for n in range(n_max + 1) if c_min[n] <= w) for w in BUDGETS]
            rep = []
            for w, nu in zip(BUDGETS, res['dp_upper']):
                n = nu
                while n > 0 and replay(x, us, pol, n, b0)[-1] > w:
                    n -= 1
                rep.append(n)
            res['dp_replayed'] = rep
            first = replay(x, us, pol, res['dp_upper'][-1], b0)
            a = pol[res['dp_upper'][-1] - 1]
            res['dp_first_u_1000'] = float(us[a[0]])
            res['worst'] = [max(p, q) for p, q in zip(res['asymmetric_search'], rep)]
        else:
            res['worst'] = res['asymmetric_search']
        out[tag] = res
        print(tag, {k: (v[-1] if isinstance(v, list) and v and not isinstance(v[0], (list, float)) else v)
                    for k, v in res.items() if k != 'bound'}, 'bound', res['bound'][-1])
        i100 = min(range(len(BUDGETS)), key=lambda j: abs(BUDGETS[j] - 100))
        print(tag, 'at 100 ETH:', {k: res[k][i100] for k in ('ethereum', 'flat', 'symmetric_search', 'worst')},
              'bound', round(res['bound'][i100], 1))
    G = G_BY_LEVEL['2023']
    # targets at or below 1/2 lose the bound: worst constant or period-2 stuffer at 1,000 ETH
    out['lower_targets_2023'] = {str(us): dict(zip(('blocks', 'pattern'), search('dynamic', b23, ustar=us, period=2)[BUDGETS[-1]]))
                                 for us in (0.50, 0.437)}
    print('lower targets', out['lower_targets_2023'])
    out['honest'] = honest_paths()
    print(json.dumps(out['honest'], indent=1))
    os.makedirs('experiments/utilization/data', exist_ok=True)
    json.dump(out, open('experiments/utilization/data/adaptive_stuffing.json', 'w'), indent=1)

    import plots.plot_stuffing_duration as psd
    os.makedirs('experiments/utilization/figures', exist_ok=True)
    payload = dict(budgets_eth=BUDGETS, blocks_sustained=dict(
        ethereum=out['2023']['ethereum'], p2s_static=out['2023']['flat'], p2s_dynamic=out['2023']['worst']))
    psd.plot_duration_by_budget(payload, 'experiments/utilization/figures/stuffing_duration_by_budget.pdf')


if __name__ == '__main__':
    main()
