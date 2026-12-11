"""Fake fccanalysis: read the histmaker script, write plausible histograms per sample."""
import os, re, sys
import numpy as np
import uproot

script = open(sys.argv[1]).read()
outdir = re.search(r'outputDir\s*=\s*"([^"]+)"', script).group(1)
samples = re.findall(r'^\s*"([^"]+)":\s*\{"fraction"', script, re.M)
names = re.findall(r'Histo1D\(\s*\(\s*"([^"]+)"\s*,\s*"[^"]*"\s*,\s*(\d+)\s*,\s*([-\d.e]+)\s*,\s*([-\d.e]+)', script, re.S)
os.makedirs(outdir, exist_ok=True)
for k, s in enumerate(samples):
    rng = np.random.default_rng(k + 1)
    with uproot.recreate(f"{outdir}/{s}.root") as f:
        for name, nb, lo, hi in names:
            nb, lo, hi = int(nb), float(lo), float(hi)
            alp = re.search(r"_alp_m([0-9p]+)_", s)
            hyp = re.search(r"_m([0-9p]+)$", name)
            if name.startswith(("mgg_m", "erecoil_m", "cosrecoil_m")) and hyp:
                mh = float(hyp.group(1).replace("p", "."))
                if alp and name.startswith("mgg_m"):
                    ma = float(alp.group(1).replace("p", "."))
                    x = rng.normal(ma, 0.02 * ma + 0.1, 4000)
                elif name.startswith("mgg_m"):
                    x = rng.exponential(25, 200000)
                else:
                    x = rng.uniform(lo, hi, 5000)
            elif name.endswith("_m") or "mass" in name:
                x = 91.19 + 2.4952 / 2 * rng.standard_cauchy(50000)
            elif name.endswith("_n") or name == "n_obj":
                x = rng.poisson(2 + k, 20000)
            else:
                x = rng.exponential((hi - lo) / 4, 30000) + lo
            c, e = np.histogram(x, nb, (lo, hi))
            f[name] = (c.astype(float), e)
print(f"fake fccanalysis wrote {len(samples)} file(s) to {outdir}")
