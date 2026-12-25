# P2S (Proposer in Two Steps)

Simulation, analysis, and prototype code for P2S, a block construction protocol that fixes a block's order before its transactions' content is readable. In step 1 the proposer orders partially hidden transactions (PHTs), whose intent fields are sealed behind a hash commitment, into a preliminary block S1, and validators attest to it. In step 2 senders reveal matching transactions (MTs), validators agree on the set E of timely reveals through signed reports with an f+1 threshold, and the final block S2 follows deterministically from (S1, E).

Run everything from this folder with its Python environment (`python3 -m venv venv && . venv/bin/activate && pip install -r requirements.txt`); paths inside scripts resolve relative to it. The Go prototype is in `real/proto` (`go test ./...`).

## Simulation Parameters and Calibration

The tables below list all simulation constants used in the paper's evaluation, with their empirical sources. Each input distribution is tagged as empirically **calibrated** or **assumed**.

### Agent-based simulation parameters (φ sweep)

| Parameter | Value | Description | Source |
|---|---|---|---|
| **MEV gain distributions** | | | |
| `MEV_MU` | ln(0.00056) | LogNormal median, standard MEV (≈ measured median) | Calibrated ‡ |
| `MEV_SIG` | 2.85 | LogNormal spread (tail) | Literature ‡ |
| `MEV_CAP` | 50.0 ETH | Single-event cap | Literature |
| `BLIND_MU` | ln(0.0003) | LogNormal median, blind PHT gain | Calibrated ‡ |
| `BLIND_SIG` | 2.5 | LogNormal spread, blind PHT gain | Literature |
| **BlindPlanterBot** | | | |
| `BLIND_FIT` | 0.10 | Blind PHT alignment rate per block | Calibrated † |
| `BLIND_SUCCESS` | 0.50 | Success given alignment | Calibrated † |
| **CrossBlockArbBot** | | | |
| `ARB_OPP_P2S` | 0.10 | Cross-DEX arb opportunity rate | Qin et al. (2021) |
| `ARB_EXEC` | 0.60 | Arb execution success rate | Qin et al. (2021) |
| `ARB_EFF` | 0.80 | Price-efficiency capture | Calibrated |
| **BlockStufferBot** | | | |
| `STUFF_N_PHTS` | 25 | Dummy PHTs per stuffing attempt (25 x 1.2M = 30M declared, a full block) | Calibrated |
| `STUFF_GAS` | 1.2M gas | Declared gas per dummy PHT | Calibrated |
| **Gas and network** | | | |
| `ḡ` | 45.1 gwei | Median base fee (1,004 mainnet blocks; block 18,749,421 is missing from the range) | Blockscout |
| Priority fee | 1.5 gwei | Median priority fee (post-Merge) | Blockscout |
| `N_p` | 5 | Proposers in test committee | Design |
| **Sweep configuration** | | | |
| \|Φ\| | 21 | φ values: 0 plus 20 log-spaced 10⁻³–1 | |
| Reps | 3 | Seeds per (φ, rep) point | |
| Blocks/pt | 3,000 | Blocks per grid point | |

† `BLIND_FIT` and `BLIND_SUCCESS` represent the information asymmetry of a blind attacker; not directly observable from public data. `scripts/blind_grid.py` sweeps both on an 11 × 11 grid (`BLIND_FIT` 0.00–0.50, `BLIND_SUCCESS` 0.00–1.00) and reports, per cell, the reservation fraction φ_plant at which the attack stops paying; results in `data/blind_grid.json`. The sweep is run against two real base-fee regimes: the 2023 cache above, and 12 × 1024-block windows sampled across the past year via `scripts/fetch_basefee_windows.py` (`data/basefee_windows.json`).

‡ The **median** (0.00056 ETH) is anchored to our own on-chain sandwich detection (55 real Uniswap V2/V3 attacks over 400 sampled mainnet blocks; see `real/data/sandwiches.json`). The **spread σ and the tail** are set from the published MEV literature (Qin et al. 2021; Chi et al. 2024, arXiv:2405.17944; Torres et al. 2024), not from that small low-fee sample, which under-counts whales; the resulting mean is ≈0.033 ETH (≈$99 at ETH=$3,000), with rare whale sandwiches reaching tens of ETH.

### Block-level simulation parameters (P2S vs. Ethereum PoS comparison)

| Parameter | Value | Description |
|---|---|---|
| Blocks simulated | 1,000 | Drawn from 1,004-block mainnet cache |
| Slot time | 12 s | Both P2S and PoS baseline |
| B1 / B2 phase | 6 s each | P2S two-step split |
| Gas limit | 30M gas | Post-EIP-1559 mainnet |
| Proposers | 5 | Round-robin slot selection |
| Base fee fraction | 80% | EIP-1559 approximation |
| Block issuance | 0 ETH | Post-Merge: execution layer has no block subsidy |
| Attester reward | 0.06 ETH/slot | Consensus-layer reward (EIP-3675 approx.) |
| Proposer tip | 10% of fees | EIP-1559 priority-fee tip to proposer |
| Sandwich success | 35% | Probability given visibility |
| Front-run success | 50% | Calibrated ‡ |
| Arb block freq. | 15% | Fraction of blocks with arb opportunity |

## Reproducibility

The two evaluation axes use distinct artifacts:

- **Network-environment figures** (latency, bandwidth, block-size, and fan-out sweeps): discrete-event simulator (`scripts/simulation/netsim.py`) run over 100 seeds (seed = 1000·s + N per run; reveal divergence samples 10,000 reveals, one per seeded network); deterministic. Fig. 5b sweeps run with no in-slot agreement round, as in Fig. 5a.
- **Agent-based MEV and φ-sweep figures**: agent simulator (`scripts/simulation/agents.py`) and sweep driver
  (`scripts/simulation/sweep.py`). Note: the φ-sweep plotting step is currently disabled in `scripts/run_all.py`
  because `plots/plot_phi_sweep.py` does not exist; no committed figure is generated from this path.
- **Block-level welfare / MEV-totals figures**: block simulator (`scripts/simulation/simulator.py`), seeded (`random.seed(42)`); deterministic.
- **Follow-up experiments**: `experiments/`, one folder per topic with its scripts, results and figures. See `experiments/README.md` for the registry and how to restore raw inputs.

The protocol logic itself — the salted-hash commitment, the expool, the two-block orchestration, the `f+1` reveal threshold, the canonical reveal set (signed reports with relay and equivocation evidence, the next slot's declaration of `E_t` with its openings and reports, the validity check every node runs on it, and the two-phase viability filter, `L_v ⊆ E_t` for attesting in the block's own slot and more than a third of that slot's head votes from the next slot on; reports are ECDSA-signed, where a deployment would aggregate BLS), the escrow validity rule, and the reservation-fee accounting — is implemented as a Go prototype with unit tests; the network simulator drives this logic to obtain the latency and bandwidth measurements.

### Figure and table provenance (paper item → generating code)

- **Figures 1 to 3** (running example, one slot by role, the attacks that need no content): TikZ diagrams in the manuscript; no data.
- **Figure 4** (a: gossip latency against committee size, b: against gossip peers): `plots/plot_netsim.py` (`netsim_latency.pdf`), `plots/plot_netsim_sweeps.py` (`netsim_sweep_peers.pdf`).
- **Figure 5** (public-field attacker net against phi): `experiments/metadata/public_field_phi.py` (data, replaying `data/experiments/_e13/sim/2023_h21600/`), then `experiments/metadata/plot_public_field_phi.py` (`experiments/metadata/figures/public_field_phi.pdf`).
- **Figure 6** (stuffing duration against budget; worst adaptive stuffer under the dynamic fee): `experiments/utilization/adaptive_stuffing.py`, which writes `experiments/utilization/figures/stuffing_duration_by_budget.pdf` in the style of `plots/plot_stuffing_duration.py`.
- **Figure 7** (honest phi path per u*, asymmetric rule s = 0.5 up, s_dn = 1/8 down): `experiments/utilization/honest_phi_by_target.py asym` (writes `experiments/utilization/data/honest_phi_by_target_asym.json`, whose u* = 0.60 path matches `adaptive_stuffing.json`'s `honest` entry), then `experiments/utilization/plot_phi_path.py asym` (`experiments/utilization/figures/phi_path_asym.pdf`).
- **Table 2** (attacks, the mechanism that answers each, and the evidence): collects the results listed here.
- **Table 3** (per-slot compute of the prototype): `go test ./canonical -run xxx -bench . -benchtime 20x -count 5` in `real/proto`; raw output in `real/data/canonical_validate_bench.txt`, medians in the paper.
- **Table 4** (one slot's message flow per design): `experiments/comparison/three_way.py` (`three_way.json`) plus the report window of `experiments/reveal_agreement/report_window.py` (`report_window.json`); the tail over 1,000 networks is `experiments/comparison/tail_latency.py`.
- **Table 5** (reveal-set divergence, canonical set, faults): `experiments/reveal_agreement/divergence.py`, `certified.py`, and `churn.py`; straddles against a fixed deadline are `fixed_deadline.py`.
- **Tables 6 and 7** (public-field leakage by feature group; public-field attacker variants): `data/experiments/e13_classify_{2023,2026}_h21600.json` (`t1`, `t2`, `t3`), `experiments/metadata/data/public_field_phi*.json`, `experiments/metadata/data/tuned_threshold.json`; the break-even reservation price is `experiments/metadata/break_even_price.py`.

Figures 4 to 7 are drawn at their final width (a column, or half a column for the two panels of Figure 4) with the shared style `experiments/common/figstyle.py` (Arial, 7 to 7.5 pt, seaborn deep palette, saved without cropping so the paper scales them by 1.0).

Not in the current manuscript: `revert_cost_lowfee.pdf` (`plots/plot_revert_compare.py`), `cumulative_mev.pdf` (`plots/plot_attack_success_cost_reward.py`) and `mev_totals_by_type.pdf` (`plots/plot_mev_comparison.py`), which stay in `code/figures/` only.


