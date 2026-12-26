# Experiments

Follow-up experiments for the P2S paper. Each topic folder holds everything for its
experiments: the scripts, `data/` (results, committed), `cache/` (raw inputs and logs,
not committed) and `figures/`. Run every script from `code/`, e.g.
`python3 experiments/metadata/selective_reveal.py`.

The paper's own simulator and figures stay in `scripts/`, `data/` and `figures/`.

## Rules for a new experiment

1. Put it in the topic folder it belongs to, or create a new topic folder.
2. Name the script after what it measures. No numbers.
3. Write only inside that folder: results to `data/<script>.json`, raw downloads to
   `cache/<script>_…/`, logs to `cache/logs/`.
4. Add a row to the table below before running it. If the name is already taken,
   pick another.

## Registry

| Folder | Script | Question | Output (`data/`) | Was |
|---|---|---|---|---|
| metadata | `router_fingerprint.py` | Can public PHT fields tell DEX-router traffic apart? | prints only | E0 |
| metadata | `fetch_swap_logs.py`, `fetch_token1.py` | Swap/Sync logs and pool tokens, 1,004-block window | `token1.json`, cache | E1 fetch, E1b |
| metadata | `pool_fingerprint.py` | What a metadata-only attacker earns, ranking PHTs by P(swap) | `pool_fingerprint.json` | E1 |
| metadata | `fetch_swap_labels.py`, `swap_labels.py` | Sender, gas, fee fields and (pool, direction) labels | cache | E7 fetch |
| metadata | `fetch_victim_history.py` | The 45 victims and each sender's earlier history | `victims.json`, cache | E7b |
| metadata | `predict_pool_direction.py` | Top-1 pool+direction prediction from public fields: p = 24% | `predict_pool_direction.json` | E7 |
| metadata | `bet_before_cards.py` | Blind-bet bound on the 45 replayed sandwiches | `bet_before_cards.json` | E6 |
| metadata | `selective_reveal.py` | Which sandwiches stay worth attempting at phi = 0.2 | `selective_reveal.json` | E8 |
| metadata | `public_field_phi.py`, `plot_public_field_phi.py` | Net of the public-field attacker (one size, four sizes) against phi, 0 to 0.5, bootstrap CI; also the source of the phi = 0.20 intervals in RQ1 and rows one and five of the multi-size appendix table; with argument `2026`, the June 2026 window and a sweep of g_floor at phi = 0.20 | `public_field_phi.json`, `public_field_phi_2026.json`, `figures/public_field_phi.pdf` | |
| metadata | `tuned_threshold.py` | Public-field attacker that plants only when its estimate clears the reservation at risk by a factor theta, theta tuned on one half of the forked test blocks and scored on the other (both directions), plus the best theta in hindsight; 2023 and 2026, phi = 0.20 | `tuned_threshold.json` | |
| metadata | `break_even_price.py` | Flat reservation price per reserved gas at which the public-field attacker's net stops being positive (2023 and 2026 windows, 0.05-gwei grid), and what imposing it through the floor costs a 150k-gas swap | `break_even_price.json` | |
| metadata | `shuffle_orders.py`, `shuffle_report.py` | Design variant: S2 executes S1's positions in a permutation the attacker cannot predict. For each forked sandwich row, replays all six orders of front leg, victim and back leg; the report scores the public-field attacker with the position fixed (as in P2S), uniformly shuffled, and in EIP-8209's order (front and victim in random order, back leg after), and EIP-8209 with its fixed 1M-gas forfeit; 2023 and 2026, phi 0 to 0.5, bootstrap CI. Not adopted in the protocol (the paper names it as future work). The exit helper is now funded after the block is mined; the 2026 blocks whose real victim the earlier pre-run funding broke were rerun, and with them the fixed order reproduces the paper's 2026 attacker; the 2023 data predate the change and show no such failure | `shuffle_2023.json`, `shuffle_2026.json`, cache | |
| eip8209 | `commit_cap.py` | Largest share of transactions EIP-8209 can commit per block (cap = gas limit / 1M) in the 2023 and 2026 windows | `commit_cap.json` | |
| reveal_agreement | `adversarial_reveal.py` | Straddling and selective reveals vs local E and f+1 rule | `adversarial_reveal.json` | E3 |
| reveal_agreement | `threshold_measured.py` | Measured disagreement under the f+1 rule | `threshold_measured.json` | E3b |
| reveal_agreement | `divergence.py` | Reveal-set divergence: straddle, partial, partition, Byzantine timing | `divergence.json` | E9 |
| reveal_agreement | `certified.py` | Canonical reveal set fixed by the next slot's S1 (L_v <= E_t <= U_v at 8/12/16 s) over the settings of `divergence.py` (reproduces its rule column), plus reports handed to one target before a cut-off and partitions of 2 to 6 s | `certified.json`; with argument `break`, two halves partitioned 6 to 12 s, `certified_break.json`; with argument `lower`, the rule with evidence carried in S1(t+1), where an honest validator checks only L_v <= E_t, `certified_lower.json` and `certified_break_lower.json` | |
| reveal_agreement | `certificate_size.py` | Propagation of the next slot's S1 carrying the evidence for E_t (openings and f+1 or N signed reports) against a PoS block, N = 1,000 | `certificate_size.json` | |
| reveal_agreement | `setunion_latency.py` | Extra latency of the set-union round at N = 1,000 | `setunion_latency.json` | E10 |
| reveal_agreement | `committee_sampling.py` | Probability that a stake-weighted reporting committee of N = 512 or 1,000 seats gives Byzantine stake (15 to 30%) the f+1 threshold | `committee_sampling.json` | |
| reveal_agreement | `report_window.py` | The report window of `divergence.py` in ms (2x report p90 = 0.45 s for 115 B) | `report_window.json` | |
| reveal_agreement | `churn.py` | Canonical reveal set (evidence-carrying rule) with 0 to 60% of seats offline, one region cut off by 0.3 to 6 s, and a missed slot (E_t declared at 24 s) against halves partitioned 4 to 20 s | `churn.json` | |
| reveal_agreement | `fixed_deadline.py` | Honest reveals against one fixed deadline (1.4x to 3x the mean reveal p90): straddles, validators reached late, reveals reaching at most f validators | `fixed_deadline.json` | |
| reorg | `head_votes.py` | Real mainnet head-vote share per slot | `head_votes.json` | E4a |
| reorg | `reorg_replay.py` | The 45 sandwiches replayed in the reorg scenario | `reorg_replay.json` | E4c |
| comparison | `head_to_head.py` | P2S vs PoS and EIP-8209 on one workload | `head_to_head.json` | E5 |
| comparison | `three_way.py` | P2S vs Shutter vs BEAT-MEV vs EIP-8209 slot time and bandwidth | `three_way.json` | E11 |
| comparison | `tail_latency.py` | Tail of the per-slot flow over 1,000 networks: each phase's time to reach 90%, 99% and all validators (mean, p50, p95, p99, max) | `tail_latency.json` | |
| comparison | `plot_slot_time.py` | Figure of slot time per design, with the reveal-set report window | `figures/slot_time.pdf` | |
| utilization | `rational_declaration.py` | Utilization under learned gas limits; u* sweep (Table 4) | `rational_declaration.json` | E2 |
| utilization | `honest_phi.py` | What honest users pay under the fee rule | `honest_phi.json` | E2b |
| utilization | `gas_margin.py` | Declaring margin x eth_estimateGas: utilization and new failures | `gas_margin.json` | E12 |
| utilization | `target_090.py` | Declaring tightly enough for u* = 0.9: how many run out of gas | `target_090.json` | E15 |
| utilization | `ustar_rerun.py [u*]` | Every u*-dependent result at another target (default 0.6) | `ustar_<u*>/`, `figures/ustar_<u*>/` | E14 |
| utilization | `honest_phi_by_target.py` | Honest phi path at u* = 0.90/0.60/0.50/0.437, as declared and at 1.2x estimate, with per-block series | `honest_phi_by_target.json` | |
| utilization | `adaptive_stuffing.py` | Sustained stuffing by an adaptive stuffer under the paper's fee model (Eq. total-fee, EIP-1559 on executed gas, phi rule with s = 0.5 up and s_dn = 1/8 down): worst case by dynamic program and pattern search, analytic bound, symmetric rule for contrast, 2023 and 2026 fees, u* = 0.50 and 0.437, honest phi path; the stuffing-duration figure | `adaptive_stuffing.json`, `figures/stuffing_duration_by_budget.pdf` | |
| utilization | `plot_phi_path.py` | Figure of the honest phi paths of `honest_phi_by_target.py` | `figures/phi_path.pdf` | |
| utilization | `honest_phi_by_target.py asym`, `plot_phi_path.py asym` | The same honest phi paths under the asymmetric rule (s = 0.5 up, s_dn = 1/8 down) | `honest_phi_by_target_asym.json`, `figures/phi_path_asym.pdf` | |
| fees | `revert_cost.py` | What a benign reverting DEX transaction pays under max(F_res, F_base) with g_floor = 2 gwei, on the 2026 and May 2022 windows of `scripts/revert_cost_analysis.py` (which priced the reservation additively) | `revert_cost.json` | |

Shared code: `common/netgraph.py` (the network model as one weighted graph; was `e_net.py`) and `common/figstyle.py` (style for figures drawn at the paper's column width).

## Not yet moved

`scripts/experiments/e13_*.py` and `data/experiments/` (PHT classification and the
end-to-end attack simulation) belong to a run that was still in progress when this folder
was set up. They move here once that run finishes.

## Inputs that need restoring or network access

- `metadata/cache/inputs_swap_logs.tgz` and `inputs_swap_labels.tgz` hold the raw on-chain
  inputs. They stay local and are not committed. Unpack with
  `tar xzf experiments/metadata/cache/inputs_swap_logs.tgz -C experiments/metadata/cache`
  (and the same for `inputs_swap_labels.tgz`), or refetch with the `fetch_*.py` scripts.
- `gas_margin.py` and `target_090.py` need an archive RPC with historical
  `eth_estimateGas` and `eth_simulateV1`: `source real/.env.local` first.
- `head_votes.py` reads the beacon chain.
