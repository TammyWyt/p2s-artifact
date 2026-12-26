#!/usr/bin/env python3
"""The public-field attacker when S2 executes S1's positions in a random order.

Variant of the protocol: after S1 is attested, S2 runs its revealed intents in a permutation of
S1's positions drawn from a seed the S1 proposer cannot predict, so the attacker commits its two
legs (front, back) without knowing whether they will bracket the victim. For every bracket the
blind attacker of scripts/experiments/e13_attack.py bets on (slippage assumption 10%, the paper's
setting), on the same fork of block n-1, this script runs the three transactions (front F,
victim V, back B) in all six orders and records the attacker's gross in ETH for each: the change
in its input-token balance plus its leftover output token valued by an exit quote at the end
state, converted at the pre-block price as e13_attack.py does. It does so for the synthetic victim
of the attacker's estimate (m_hat) and, where the guess was right, for the real victim with its
real calldata and slippage bound. The legs are the committed ones: the front size of the estimate,
and a back leg that sells whatever the attacker holds of the output token.

Results per block go to data/experiments/_e13/sim/{win}_shuffle/{n}.json; shuffle_report.py applies
the fee rule. Usage: shuffle_orders.py WINDOW [--workers 2]"""
import argparse, collections as C, itertools, json, os, sys, time, traceback
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(CODE, 'scripts', 'experiments'))
from e13_sim import Anvil, V4Keys, EOA, reserve_slot, h32  # noqa: E402
from e13_attack import label_to_input, retry, kind  # noqa: E402

ROOT = os.path.join(CODE, 'data', 'experiments')
SLIP = '0.1'
ORDERS = [''.join(o) for o in itertools.permutations('FVB')]


def exit_quote(a, pool, ver, key, z, amt, token):
    """Value of the attacker's leftover output token: a quote of selling it from the 'exit' helper,
    funded only now, after the block is mined and inside the run's snapshot. Funding it before the
    run would mint the token out of thin air while the legs and the victim execute, which changes
    how fee-on-transfer and reflection tokens behave and can make the real victim's trade fail."""
    who = a.deploy('exit')
    a.call('anvil_dealERC20', [who, token, hex(a.BIG)])
    a.call('anvil_setStorageAt', [who, reserve_slot(token), '0x' + h32(a.balance(token, who))])
    r = a.eth_call(who, a.leg_data(pool, ver, key, z, amt))
    return int(r, 16) if r and r != '0x' else 0


def _run_order(a, pool, ver, key, z, front, victim, ts, order):
    """One block holding the attacker's legs and the victim in `order`. Returns the attacker's gross
    (input token units, leftover output valued at the end state), the victim's status and output,
    and the gas of the attacker's legs. State is reverted afterwards."""
    A = a.deploy('attacker')
    Vs = a.deploy('victim') if victim[0] == 'synthetic' else None
    tin, tout = a.io(pool, ver, key, z)
    a.fund(tin, A)
    if Vs:
        a.fund(tin, Vs)
    snap = a.call('evm_snapshot', [])
    try:
        a0 = a.balance(tin, A)
        o0 = a.balance(tout, A)
        v0 = a.balance(tout, Vs) if Vs else None
        a.call('evm_setAutomine', [False])
        hs, who = [], []
        for c in order:
            if c == 'F':
                hs.append(a.send(EOA, A, a.leg_data(pool, ver, key, z, front)))
            elif c == 'B':
                hs.append(a.send(EOA, A, a.leg_data(pool, ver, key, not z, 0)))
            elif victim[0] == 'real':
                t = victim[1]
                hs.append(a.send(t['s'], t['to'], t['input'], t['value'], max(t['gas'], 300_000)))
            elif victim[0] == 'synthetic':
                hs.append(a.send(EOA, Vs, a.leg_data(pool, ver, key, z, victim[1])))
            else:
                continue
            who.append(c)
        a.call('anvil_setNextBlockBaseFeePerGas', ['0x0'])
        if ts:
            last = int(a.call('eth_getBlockByNumber', ['latest', False])['timestamp'], 16)
            ts_ = ts if ts > last else last + 1
        a.call('evm_mine', [{'timestamp': ts_}] if ts else [])
        rc = [a.call('eth_getTransactionReceipt', [h]) for h in hs]
        st = {c: (int(r['status'], 16) if r else -1) for c, r in zip(who, rc)}
        gas = sum(int(r['gasUsed'], 16) for c, r in zip(who, rc) if r and c in 'FB')
        d_in = a.balance(tin, A) - a0
        left = a.balance(tout, A) - o0
        exit_in = exit_quote(a, pool, ver, key, not z, left, tout) if left > 0 else 0
        vic_out = (a.balance(tout, Vs) - v0) if Vs else None
        return dict(gross_in=d_in + exit_in, status=st, victim_out=vic_out, leg_gas=gas)
    finally:
        a.call('evm_revert', [snap])
        # evm_revert keeps the pool: a transaction left pending there (e.g. one the block could not
        # take) would shift the sender's nonce and keep every later run from being mined
        a.call('anvil_dropAllTransactions', [])
        a.call('evm_setAutomine', [True])


def run_order(a, *args):
    r = _run_order(a, *args)
    if -1 in r['status'].values():          # a leg or the victim was not mined: run it again on a clean pool
        r = _run_order(a, *args)
        if -1 in r['status'].values():
            raise RuntimeError('unmined transaction')
    return r


def run_block(job):
    import multiprocessing as mp
    win, n = job
    out_p = f'{ROOT}/_e13/sim/{win}_shuffle/{n}.json'
    if os.path.exists(out_p):
        return n, 'cached'
    rec0 = json.load(open(f'{ROOT}/_e13/sim/{win}_h21600/{n}.json'))
    rows = [x for x in rec0['p2s'] if (e := x['by_slip'].get(SLIP)) and e['m_hat'] > 0 and e['front'] > 0]
    rec = dict(n=n, bf=rec0['bf'], rows=[], skipped=C.Counter())
    if rows:
        d = json.load(open(f'{ROOT}/_e13/blocks/{n}.json'))
        txs = {t['h']: t for t in d['txs']}
        preds = {p['h']: p for p in PREDS[n]}
        K = V4Keys()
        a = Anvil(0, n - 1)
        try:
            for name in ('attacker', 'victim', 'probe', 'exit'):
                a.deploy(name)
            for x in rows:
                e = x['by_slip'][SLIP]
                c = preds[x['h']]['top'][0]
                pool, z, ver = c['pool'], c['dir'] == 0, x['ver']
                key = K.get(pool) if ver == 4 else None
                try:
                    tin, _ = a.io(pool, ver, key, z)
                    size = label_to_input(a, pool, ver, key, z, c['size'])
                    q = a.quote(pool, ver, key, z, size, a.deploy('probe'))
                    row = dict(h=x['h'], p=x['p'], correct=x['correct'], front=e['front'], est={}, real={})
                    for o in ORDERS:
                        r = retry(lambda: run_order(a, pool, ver, key, z, e['front'], ('synthetic', size), d['ts'], o))
                        if r['victim_out'] is None or r['victim_out'] < 0.9 * q:
                            # the synthetic victim's 10% bound would revert it: run the order without it
                            r = retry(lambda: run_order(a, pool, ver, key, z, e['front'], ('none', None), d['ts'], o))
                            r['victim_reverted'] = 1
                        g = a.to_eth(tin, r['gross_in'], pool, ver, key, z)
                        row['est'][o] = dict(gross=g, leg_gas=r['leg_gas'], victim_reverted=r.get('victim_reverted', 0))
                    if x['correct'] and e['realized_gross'] is not None and x['h'] in txs:
                        for o in ORDERS:
                            r = retry(lambda: run_order(a, pool, ver, key, z, e['front'], ('real', txs[x['h']]), d['ts'], o))
                            g = a.to_eth(tin, r['gross_in'], pool, ver, key, z)
                            row['real'][o] = dict(gross=g, leg_gas=r['leg_gas'], victim_ok=int(r['status'].get('V') == 1))
                    rec['rows'].append(row)
                except Exception as ex:
                    rec['skipped'][kind(ex)] += 1
                    if len(rec.setdefault('err', [])) < 5:
                        rec['err'].append(traceback.format_exc()[-400:])
        finally:
            a.close()
    os.makedirs(os.path.dirname(out_p), exist_ok=True)
    json.dump(rec, open(out_p, 'w'))
    return n, len(rec['rows'])


PREDS = {}


def init(win):
    for p in json.load(open(f'{ROOT}/_e13/preds_{win}_h21600.json')):
        PREDS.setdefault(p['n'], []).append(p)


def worker(job):
    try:
        return run_block(job)
    except Exception:
        return job[1], 'fail', traceback.format_exc()[-300:]


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('win')
    ap.add_argument('--workers', type=int, default=2)
    ap.add_argument('--limit', type=int, default=0)
    A = ap.parse_args()
    init(A.win)
    import glob
    blocks = sorted(int(os.path.basename(f)[:-5]) for f in glob.glob(f'{ROOT}/_e13/sim/{A.win}_h21600/*.json'))
    if A.limit:
        blocks = blocks[:A.limit]
    with Pool(A.workers, initializer=init, initargs=(A.win,)) as P:
        for k, r in enumerate(P.imap_unordered(worker, [(A.win, n) for n in blocks])):
            print(k, r, flush=True)
    print('done', flush=True)
