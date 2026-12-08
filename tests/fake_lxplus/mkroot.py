import sys, os, numpy as np, uproot
p=sys.argv[1]; os.makedirs(os.path.dirname(p), exist_ok=True)
rng=np.random.default_rng(1)
m=91.19+2.4952/2*rng.standard_cauchy(50000); m=m[(m>60)&(m<120)]
c,e=np.histogram(m,300,(60,120))
with uproot.recreate(p) as f:
    f["zmumu_m"]=(c.astype(float),e)
    f["muons_n"]=np.histogram(rng.poisson(2,1000),6,(0,6))
