"""SimPO on the drift plane (exploratory, post hoc; Docs/drift_frontier.md section 9).

  cd src/analysis && python drift_frontier_simpo.py

Qwen3-4B, HaluEval val, seed means per (rho, step) over seeds 0 and 1 at rho = 0, 0.001, 0.003, 0.01, 1, for SimPO
(beta 2.5, gamma 1.25) and DPO (beta 0.1) on the same rho. Scores the frozen DPO smooth form on the SimPO frontier, refits the
smooth form to each, and prints the largest du reachable within a few drift limits. Prints only; writes nothing."""

import sys, json
import numpy as np, drift_frontier as d
from scipy.optimize import curve_fit
R=d.ROOT/"results/qwen3-4b/runs"
RH=[0,0.001,0.003,0.01,1]
def traj(fmt):
    pts=[]
    for r in RH:
        zs=[np.load(R/fmt.format(r=r,s=s)/"quartet_scores.npz") for s in (0,1)]
        st=np.intersect1d(zs[0]["val_steps"],zs[1]["val_steps"])
        b=np.stack([z["val_full"][np.isin(z["val_steps"],st)] for z in zs])
        for i,(u,x,y) in enumerate(zip(d.U(b).mean((0,2)),np.sqrt((d.V(b)**2).mean((0,2))),np.sqrt((d.W(b)**2).mean((0,2))))): pts.append((u,x,y,r))
    return np.array(pts)
sim=traj("simpo_rho{r:g}_lr5e-06_beta2.5_gamma1.25_seed{s}")
dpo5=traj("rho{r:g}_lr5e-06_beta0.1_seed{s}")
T,_,_,_=d.trajectories("qwen3-4b"); dall=d.points(T)
st=json.load(open(d.ROOT/"results/qwen3-4b/figures/drift_frontier.json"))["smooth"]
pS=[st[k] for k in ("c","a1","d1","a2","d2")]
def grid(P,xmax,ymax):
    A=np.geomspace(0.3,xmax,80); B=np.linspace(0,ymax,80); X,Y=np.meshgrid(A,B)
    return (X.ravel(),Y.ravel()), np.where((P[:,1]<=X[...,None])&(P[:,2]<=Y[...,None]),P[:,0],0).max(-1).ravel()
def fit(xy,f,P):
    p,_=curve_fit(d.prod,xy,f,p0=[P[:,0].max(),.6,np.median(P[:,1]),3,np.median(P[:,2])],maxfev=200000); return p
fmt=lambda p:"c %.0f  a1 %.2f  d1 %.1f  a2 %.2f  d2 %.1f"%tuple(p)
print("checkpoints: SimPO %d, DPO 5-rho %d, DPO all %d"%(len(sim),len(dpo5),len(dall)))
for nm,P in [("SimPO",sim),("DPO 5-rho",dpo5)]:
    print(f"{nm}: du max {P[:,0].max():.1f}, x range {P[:,1].min():.1f}-{P[:,1].max():.1f}, y range {P[:,2].min():.1f}-{P[:,2].max():.1f}")
xmax=1.05*max(sim[:,1].max(),dall[:,1].max()); ymax=1.05*max(sim[:,2].max(),dall[:,2].max())
xy,fS=grid(sim,xmax,ymax); _,fD=grid(dall,xmax,ymax); _,fD5=grid(dpo5,xmax,ymax)
print("\nOn a common grid (X to %.0f, Y to %.1f):"%(xmax,ymax))
print("  DPO smooth fit (frozen) scored on SimPO frontier: R2 %.3f"%d.r2(fS,d.prod(xy,*pS)))
print("  DPO observed frontier used as prediction of SimPO's: R2 %.3f"%d.r2(fS,fD))
print("  check: DPO smooth fit on DPO 5-rho frontier: R2 %.3f"%d.r2(fD5,d.prod(xy,*pS)))
pSim=fit(xy,fS,sim); pD5=fit(xy,fD5,dpo5)
print("  refit SimPO:    "+fmt(pSim)+"  R2 %.3f"%d.r2(fS,d.prod(xy,*pSim)))
print("  refit DPO 5-rho: "+fmt(pD5)+"  R2 %.3f"%d.r2(fD5,d.prod(xy,*pD5)))
print("  DPO all-rho:     "+fmt(pS))
print("  grid cells where SimPO frontier > DPO frontier by >5 nats: %.0f%%, DPO > SimPO by >5: %.0f%%"%(100*((fS-fD)>5).mean(),100*((fD-fS)>5).mean()))
for X,Y in [(10,6),(15,7),(20,8),(30,9),(50,11)]:
    m=lambda P:P[(P[:,1]<=X)&(P[:,2]<=Y),0].max(initial=0)
    print(f"  F({X},{Y}): SimPO {m(sim):.0f}  DPO {m(dall):.0f}")
