"""Share of transactions EIP-8209 can protect per block in the two attack windows.

EIP-8209 caps commitments at MAX_COMMITS_PER_BLOCK = block_gas_limit // COMMIT_GAS_RESERVATION,
with COMMIT_GAS_RESERVATION = 1,000,000 (the EIP's Constants table). For every block of the
2023 and 2026 windows this compares the cap with the number of transactions the block carried,
and reports the largest share of transactions that could have been committed. Transactions
beyond the cap travel in the clear.

Input: data/experiments/_e13/blocks/{n}.json (fields gl, txs), written by the E13 fetcher.
Output: experiments/eip8209/data/commit_cap.json. Usage: commit_cap.py
"""
import glob, json, os, statistics as S

ROOT = os.path.join(os.path.dirname(__file__), '..', '..')
RESERVATION = 1_000_000
WINDOWS = {'2023': (18_000_000, 20_000_000), '2026': (25_000_000, 26_000_000)}


def main():
    blocks = [json.load(open(f)) for f in glob.glob(f'{ROOT}/data/experiments/_e13/blocks/*.json')]
    out = {}
    for win, (lo, hi) in WINDOWS.items():
        bs = sorted((b for b in blocks if lo <= b['n'] < hi), key=lambda b: b['n'])
        txs = [len(b['txs']) for b in bs]
        cap = [b['gl'] // RESERVATION for b in bs]
        out[win] = dict(
            blocks=len(bs), first=bs[0]['n'], last=bs[-1]['n'],
            gas_limit=[min(b['gl'] for b in bs), max(b['gl'] for b in bs)],
            mean_txs=round(S.mean(txs), 1), cap=[min(cap), max(cap)],
            max_protected_share=round(sum(min(c, t) for c, t in zip(cap, txs)) / sum(txs), 4),
            blocks_over_cap=sum(t > c for c, t in zip(cap, txs)))
        print(win, out[win])
    os.makedirs(f'{ROOT}/experiments/eip8209/data', exist_ok=True)
    json.dump(out, open(f'{ROOT}/experiments/eip8209/data/commit_cap.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
