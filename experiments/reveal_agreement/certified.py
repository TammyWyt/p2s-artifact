#!/usr/bin/env python3
# run from code/
"""Canonical reveal set fixed by the next slot's S1, over the attack settings of divergence.py.

Rule. The proposer of slot t+1 declares E_t in its S1, built at 12 s: rho is in E_t iff it
holds >= f+1 reports for rho. An honest validator v attests to that S1 iff
    L_v  is a subset of  E_t  is a subset of  U_v,
L_v = {rho : >= f+1 reports reached v by 8 s},  U_v = {rho : >= f+1 reports reached v by 16 s}
(the attestation deadline of slot t+1). Reveals start at the 4 s attestation deadline of slot t,
the reveal deadline is 4 s + 1.4 x the reveal p90, and holders report at the deadline, so the
cut-offs are relative to that deadline. A slot fails when an honest proposer's E_t is rejected
by at least one honest validator. Once some S1(t+1) is attested, every honest validator executes
the same E_t, so a failure here costs liveness (attestations withheld) and never agreement.

The loops of divergence.py are copied verbatim (same RNG draws), so rule_div must reproduce
divergence.json; the proposer is chosen without drawing from the RNG. Settings e (Byzantine
reports handed to one target just before a cut-off) and c_long (partitions of 2 to 6 s) draw
from a separate RNG after the copied loops."""
import json, os, sys
from multiprocessing import Pool
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','common'))
from netgraph import *
N=1000;f=(N-1)//3;K=150;MT=371;NETS=20;SL=50
REPS={'full_4950B':K*33,'bitmap_115B':115}
WM=(1.4,2.0,3.0)
DA=(0,10,25,50,75,100,125,150,175,200,250,300)
REVEAL_START=4.0; T_LOW=8.0; T_BUILD=12.0; T_ATT=16.0
# 'lower': the rule with evidence carried in S1(t+1), where E_t's upper bound is a validity check on
# the f+1 reports the block carries, so an honest validator checks only L_v <= E_t (U_v unbounded)
ARGS=[a for a in sys.argv[1:]]; LOWER='lower' in ARGS; SUF='_lower' if LOWER else ''
if LOWER: T_ATT=1e9
def dec(hold,dR,W,t=None):
    a=dR[np.ix_(np.flatnonzero(hold),np.arange(N))]<=W
    return a.sum(0)>=f+1
def cert_ok(arr,p,hon,cut):
    """arr: (reports x N) arrival times for one reveal, relative to the reveal deadline.
    True iff every honest validator accepts the honest proposer p's decision."""
    lo,bu,hi=cut
    inP=(arr[:,p]<=bu).sum()>=f+1
    L=(arr[:,hon]<=lo).sum(0)>=f+1; U=(arr[:,hon]<=hi).sum(0)>=f+1
    return bool((~L|inP).all() and (~inP|U).all())
def cert_ok_many(H,dRp,p,cut):
    """K reveals at once: H (K x N) holders, dRp report arrival matrix; all validators honest."""
    lo,bu,hi=cut
    Hf=H.astype(np.float32)   # float32 counts are exact up to 2^24 and use BLAS
    c=lambda T:(Hf@(dRp<=T).astype(np.float32))>=f+1
    L=c(lo);U=c(hi);inP=c(bu)[:,p]
    return bool((~L|inP[:,None]).all() and (inP[:,None]<=U).all())
def worker(i):
    net=ns.Net(N,seed=104729*(i+1)+N); R=np.random.default_rng(i); M=apsp(net,MT)
    p90=np.percentile(M,90,axis=1).mean(); D=1.4*p90; out=[]
    dl0=REVEAL_START+D; cut=(T_LOW-dl0,T_BUILD-dl0,T_ATT-dl0)
    allv=np.arange(N)
    def add(k,local,rule,inc,cert): out.append((k,int(local),int(rule),float(inc),int(not cert)))
    for rn,rs in REPS.items():
        dR=apsp(net,rs); pr=np.percentile(dR,90,axis=1).mean()
        for wm in WM:
            W=wm*pr; tag=f'{rn}|W={wm}'
            for s in range(SL):
                src=R.integers(N); o=np.sort(M[src]); p=(src+1+s)%N
                for d in DA:
                    h=(D-d/1000+M[src])<=D; inc=dec(h,dR,W)
                    add(f'a|delta={d}|{tag}',0<h.sum()<N,0<inc.sum()<N,inc.mean(),cert_ok(dR[h],p,allv,cut))
                for x in (0,1,5,20):
                    t=o[f+x]+1e-9; h=M[src]<=t; inc=dec(h,dR,W)
                    add(f'a*|holders=f+1+{x}|{tag}',0<h.sum()<N,0<inc.sum()<N,inc.mean(),cert_ok(dR[h],p,allv,cut))
                for q in (.1,.25,.334,.5,.75):
                    S=R.choice(N,int(q*N),replace=False); m=M[S].min(0)
                    for d in (0,25,50,100):
                        h=m<=d/1000; inc=dec(h,dR,W)
                        add(f'b|q={q}|delta={d}|{tag}',0<h.sum()<N,0<inc.sum()<N,inc.mean(),cert_ok(dR[h],p,allv,cut))
                B=R.choice(N,f,replace=False); hon=np.setdiff1d(np.arange(N),B)
                for h0 in (1,50):
                    H=R.choice(hon,h0,replace=False); ph=hon[(s*7919+h0)%len(hon)]
                    for frac in (.5,.8,1.0):
                        base=(dR[H]<=W).sum(0)
                        t=W-frac*np.percentile(dR[B],90,axis=1).mean()
                        cnt=base+((t+dR[B])<=W).sum(0); inc=cnt[hon]>=f+1
                        # Byzantine reports straddling each cut-off of the rule, released the same way
                        ok=True
                        for T in cut:
                            tb=T-frac*np.percentile(dR[B],90,axis=1).mean()
                            arr=np.vstack([dR[H],tb+dR[B]])
                            ok&=cert_ok(arr,ph,hon,cut)
                        add(f'd|h={h0}|release_frac={frac}|{tag}',True,0<inc.sum()<len(hon),inc.mean(),ok)
        for q in (.10,.20,.33):
            part=np.zeros(N,bool); part[R.choice(N,int(q*N),replace=False)]=True
            for dl in (100,300,1000):
                Mp=apsp(net,MT,part,dl/1000); dRp=apsp(net,rs,part,dl/1000)
                prp=np.percentile(dRp,90,axis=1).mean(); pr0=pr
                for wm in WM:
                    W=wm*pr0; tag=f'{rn}|W={wm}'
                    for s in range(SL):
                        ss=R.integers(N,size=K); loc=rule=False; ex=0
                        H=Mp[ss]<=D
                        cnt=(H.astype(np.int32)@(dRp<=W).astype(np.int32))
                        inc=cnt>=f+1
                        rule=bool(((inc.sum(1)>0)&(inc.sum(1)<N)).any()); loc=bool(((H.sum(1)>0)&(H.sum(1)<N)).any())
                        p=(s*7919+dl)%N
                        add(f'c|q={q}|Delta={dl}|{tag}',loc,rule,inc.mean(),cert_ok_many(H,dRp,p,cut))
    # --- settings beyond divergence.py, own RNG ---
    R2=np.random.default_rng(10_000+i); rs=REPS['bitmap_115B']; dR=apsp(net,rs)
    # e: f Byzantine reports for a reveal held by h0 honest validators, handed to one target
    #    (the proposer, or one honest validator) eps before a cut-off; honest nodes relay them.
    for s in range(SL):
        B=R2.choice(N,f,replace=False); hon=np.setdiff1d(np.arange(N),B)
        p=hon[R2.integers(len(hon))]; tgt=hon[R2.integers(len(hon))]
        for h0 in (1,50):
            H=R2.choice(hon,h0,replace=False)
            for ci,cn in enumerate(('low','build','att')):
                for who,x in (('proposer',p),('validator',tgt)):
                    t=cut[ci]-1e-3
                    arr=np.vstack([dR[H],np.tile(t+dR[x],(f,1))])
                    arr[h0:,x]=t
                    add(f'e|h={h0}|cutoff={cn}|to={who}',True,True,0.0,cert_ok(arr,p,hon,cut))
    # c_long: partitions of 2 to 6 s through the whole slot, 150 honest reveals
    for q in (.10,.20,.33):
        part=np.zeros(N,bool); part[R2.choice(N,int(q*N),replace=False)]=True
        for dl in (2000,3000,3500,4000,6000):
            Mp=apsp(net,MT,part,dl/1000); dRp=apsp(net,rs,part,dl/1000)
            for s in range(SL):
                ss=R2.integers(N,size=K); H=Mp[ss]<=D; p=R2.integers(N)
                add(f'c_long|q={q}|Delta={dl}',True,True,0.0,cert_ok_many(H,dRp,p,cut))
    return out
def worker_break(i):
    """Where the rule first fails: two halves (q = 0.5, so each side alone has f+1 reports)
    partitioned by 6 to 12 s, 150 honest reveals per slot."""
    net=ns.Net(N,seed=104729*(i+1)+N); M=apsp(net,MT); p90=np.percentile(M,90,axis=1).mean(); D=1.4*p90
    dl0=REVEAL_START+D; cut=(T_LOW-dl0,T_BUILD-dl0,T_ATT-dl0); out=[]
    R3=np.random.default_rng(20_000+i); rs=REPS['bitmap_115B']
    part=np.zeros(N,bool); part[R3.choice(N,N//2,replace=False)]=True
    for dl in (6000,7000,8000,9000,10000,12000):
        Mp=apsp(net,MT,part,dl/1000); dRp=apsp(net,rs,part,dl/1000)
        for s in range(SL):
            ss=R3.integers(N,size=K); H=Mp[ss]<=D; p=R3.integers(N)
            out.append((f'c_half|q=0.5|Delta={dl}',1,1,0.0,int(not cert_ok_many(H,dRp,p,cut))))
    return out
if __name__=='__main__' and 'break' in ARGS:
    with Pool(9) as pl: res=pl.map(worker_break,range(NETS))
    A={}
    for r in res:
        for k,l,u,i,c in r:
            e=A.setdefault(k,[0,0]); e[0]+=1; e[1]+=c
    rows=[dict(setting=k,slots=v[0],cert_fail=v[1]/v[0],cert_ci95=wilson(v[1],v[0])) for k,v in sorted(A.items())]
    json.dump(dict(N=N,f=f,K=K,nets=NETS,slots_per_net=SL,rows=rows),
              open(f'experiments/reveal_agreement/data/certified_break{SUF}.json','w'),indent=1)
    print('certified break done',len(rows))
elif __name__=='__main__':
    with Pool(9) as pl: res=pl.map(worker,range(NETS))
    A={}
    for r in res:
        for k,l,u,i,c in r:
            e=A.setdefault(k,[0,0,0,0.0,0]); e[0]+=1;e[1]+=l;e[2]+=u;e[3]+=i;e[4]+=c
    rows=[dict(setting=k,slots=v[0],local_div=v[1]/v[0],rule_div=v[2]/v[0],cert_fail=v[4]/v[0],
               cert_ci95=wilson(v[4],v[0])) for k,v in sorted(A.items())]
    json.dump(dict(N=N,f=f,K=K,nets=NETS,slots_per_net=SL,cutoffs_s=dict(reveal_start=REVEAL_START,
              low=T_LOW,build=T_BUILD,attest=T_ATT),rows=rows),
              open(f'experiments/reveal_agreement/data/certified{SUF}.json','w'),indent=1)
    print('certified done',len(rows))
