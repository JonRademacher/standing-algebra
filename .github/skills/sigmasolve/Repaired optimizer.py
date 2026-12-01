import json, hashlib, time
import numpy as np
from scipy.optimize import least_squares

SEED=20261201
rng=np.random.default_rng(SEED)

def mm_tensor(n):
 d=n*n; T=np.zeros((d,d,d))
 for i in range(n):
  for j in range(n):
   for k in range(n): T[i*n+j,j*n+k,k*n+i]=1.0
 return T

def unpack(x,d,r):
 s=d*r; return x[:s].reshape(d,r),x[s:2*s].reshape(d,r),x[2*s:].reshape(d,r)

def residual(x,T,d,r):
 A,B,C=unpack(x,d,r)
 return (np.einsum('ir,jr,kr->ijk',A,B,C,optimize=True)-T).ravel()

def strassen_seed():
 # factors for 2x2 Strassen tensor, vector order [a11,a12,a21,a22], etc.
 A=np.array([[1,1,0,-1,0,1,0], [0,0,1,0,0,1,0], [0,0,0,1,0,0,1], [1,0,-1,0,1,0,-1]],float)
 B=np.array([[1,0,0,1,-1,0,1], [0,0,0,0,1,1,0], [0,1,0,0,0,0,1], [1,-1,1,0,0,1,0]],float)
 # output linear forms translated to tensor third leg e_ki, whose vectorization order is [c11,c21,c12,c22]
 # M1..M7 contributions to standard C=[c11,c12,c21,c22]
 Cstd=np.array([[1,0,0,1], [0,0,1,-1], [0,1,0,1], [1,0,0,0], [-1,1,0,0], [0,0,0,1], [0,0,1,0]],float).T
 C=Cstd[[0,2,1,3],:]
 return A,B,C

def known_seed(n,r):
 if n==2 and r==7: return strassen_seed()
 return None

def search(n,r,starts,max_nfev):
 T=mm_tensor(n); d=n*n; best=None; ledger=[]
 seeds=[]
 ks=known_seed(n,r)
 if ks is not None:
  A,B,C=ks; seeds.append(('known_exact',np.concatenate([A.ravel(),B.ravel(),C.ravel()])))
 for s in range(starts): seeds.append((f'random_{s}',rng.normal(0,0.35,3*d*r)))
 for label,x0 in seeds:
  # repair: trf supports underdetermined residual systems where LM fails (e.g. n=2,r>=6)
  z=least_squares(residual,x0,args=(T,d,r),method='trf',max_nfev=max_nfev,
                  ftol=1e-12,xtol=1e-12,gtol=1e-12,verbose=0)
  rel=np.linalg.norm(z.fun)/np.linalg.norm(T); mx=np.max(np.abs(z.fun))
  rec={'start':label,'relative_frobenius_residual':float(rel),'max_abs_residual':float(mx),'nfev':z.nfev,'status':int(z.status),'method':'trf'}
  ledger.append(rec)
  if best is None or rel<best[0]: best=(rel,mx,z.x,rec)
 A,B,C=unpack(best[2],d,r)
 return {'n':n,'rank_candidate':r,'target_exponent':float(np.log(r)/np.log(n)),
         'beats_9_over_4':bool(np.log(r)/np.log(n)<2.25),'best':best[3],
         'accept_exact_threshold':1e-10,'accepted_exact':bool(best[0]<1e-10),
         'ledger':ledger,'factors':{'A':A.tolist(),'B':B.tolist(),'C':C.tolist()}}

cases=[(2,6,12,2500),(2,7,8,1500)]
out={'experiment':'SigmaSolve repaired optimizer controls','seed':SEED,'optimizer':'scipy least_squares(method=trf)','cases':[],'controls':{'rank6_expected':'reject (2x2 MM rank is not <=6)','rank7_expected':'accept known Strassen decomposition'},'limitations':['Numerical failure is not a rank lower bound.','Exact acceptance here means numeric residual below 1e-10; algebraic certification is separate.']}
for c in cases:
 t=time.time(); q=search(*c);q['wall_seconds']=time.time()-t;out['cases'].append(q);print(c,q['best']['relative_frobenius_residual'],q['accepted_exact'],q['best']['start'])
open('/mnt/data/MM_2x2_Controls_Repaired.json','w').write(json.dumps(out,indent=2))
with open('/mnt/data/MM_2x2_Controls_Repaired.md','w') as f:
 f.write('# Repaired 2x2 controls\n\n')
 for q in out['cases']:
  f.write(f"- rank {q['rank_candidate']}: residual {q['best']['relative_frobenius_residual']:.12e}; accepted={q['accepted_exact']}; best_start={q['best']['start']}\n")
 f.write('\nInterpretation: rank-7 is a positive optimizer/reconstruction control; rank-6 failure is negative search evidence only, not a lower-bound proof.\n')
for p in ['/mnt/data/sigmasolve_tensor_search_repaired.py','/mnt/data/MM_2x2_Controls_Repaired.json','/mnt/data/MM_2x2_Controls_Repaired.md']:
 print(hashlib.sha256(open(p,'rb').read()).hexdigest(),p)
