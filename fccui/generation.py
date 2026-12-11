"""Generate your own simulated samples: MadGraph -> Pythia8 -> Delphes (IDEA) -> EDM4hep.

The chain, step by step
-----------------------
1. **MadGraph5_aMC@NLO** computes the hard collision from a physics *model*
   (here the public ALP model, "ALP_linear_UFO") and writes events as an
   LHE file: a list of the outgoing particles of each collision, plus the
   process cross-section.
2. **Pythia8** reads the LHE file and adds what happens next (radiation,
   hadronisation, decays) and the beam-spot spread of FCC-ee.
3. **Delphes** pretends to be the IDEA detector: it smears energies with the
   detector resolution, applies efficiencies and builds photons, jets, ...
4. The result is written as **EDM4hep**, the same format as the central
   samples, so every panel in this console can read it.

Steps 2-4 are one Key4hep program: `DelphesPythia8_EDM4HEP`.

Everything lives on lxplus under ~/<work>/gen/<sample>/ (one folder per sample)
and ~/<work>/tools/ (MadGraph, the ALP model, the detector cards).
"""
from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from fccui.remote import Remote, RemoteError

ALP_PDG = 9000005
CARDS_URL = "https://raw.githubusercontent.com/HEP-FCC/FCC-config/winter2023/FCCee/Delphes"
ALP_MODEL_URL = "https://cp3.irmp.ucl.ac.be/projects/feynrules/raw-attachment/wiki/ALPsEFT/ALP_linear_UFO.tar.gz"
MG_URL = "https://github.com/mg5amcnlo/mg5amcnlo/archive/refs/tags/v3.6.3.tar.gz"

PROCESSES = {
    "alp": "ALP signal: e⁺e⁻ → γ a,  a → γγ",
    "aaa": "Background: e⁺e⁻ → γγγ",
}


@dataclass
class GenOptions:
    process: str = "alp"
    ecm: float = 91.188
    masses: str = "5, 10, 20, 30, 40, 50, 60, 70, 80"   # GeV, for the ALP signal
    events: int = 10000
    min_photon_e: float = 1.0      # GeV, MadGraph cut (needed for γγγ: soft photons diverge)
    max_photon_eta: float = 3.0
    alp_name: str = "ax"           # the ALP's name inside the model
    model: str = "ALP_linear_UFO"
    seed: int = 1
    flavour: str = "workday"
    tag: str = ""

    def mass_list(self) -> list[float]:
        return [float(m) for m in re.split(r"[,\s]+", self.masses.strip()) if m]

    def sample_names(self) -> list[tuple[str, float | None]]:
        e = f"ecm{self.ecm:g}".replace(".", "p")
        suffix = f"_{self.tag}" if self.tag else ""
        if self.process == "alp":
            return [(f"mg_ee_alp_m{m:g}_{e}{suffix}".replace(".", "p"), m) for m in self.mass_list()]
        return [(f"mg_ee_aaa_{e}{suffix}", None)]


# --------------------------------------------------------------------------
# Scripts written to lxplus
# --------------------------------------------------------------------------
def setup_tools_script(tools: str) -> str:
    """One-time preparation of MadGraph, the ALP model and the Delphes cards."""
    return f"""set -e
TOOLS={tools}
mkdir -p $TOOLS/models $TOOLS/cards
cd $TOOLS

echo "== MadGraph =="
MG=""
if command -v mg5_aMC >/dev/null 2>&1; then MG=$(command -v mg5_aMC); echo "found in Key4hep: $MG"; fi
if [ -z "$MG" ]; then
  MG=$(ls -d /cvmfs/sft.cern.ch/lcg/releases/madgraph5amc/3.*/x86_64-el9-*/bin/mg5_aMC 2>/dev/null | grep -v atlas | sort -V | tail -1 || true)
  [ -n "$MG" ] && echo "found on CVMFS (LCG): $MG"
fi
if [ -z "$MG" ] && [ -x $TOOLS/MG5/bin/mg5_aMC ]; then MG=$TOOLS/MG5/bin/mg5_aMC; echo "already installed: $MG"; fi
if [ -z "$MG" ]; then
  echo "downloading MadGraph from {MG_URL}"
  curl -sSL -o mg5.tar.gz {shlex.quote(MG_URL)}
  mkdir -p MG5 && tar xzf mg5.tar.gz -C MG5 --strip-components=1 && rm mg5.tar.gz
  MG=$TOOLS/MG5/bin/mg5_aMC
fi
echo "$MG" > $TOOLS/mg5_path
echo "using $MG"

echo "== ALP model =="
if [ ! -d $TOOLS/models/ALP_linear_UFO ]; then
  curl -sSL -o alp.tgz {shlex.quote(ALP_MODEL_URL)}
  tar xzf alp.tgz -C $TOOLS/models && rm alp.tgz
fi
ls $TOOLS/models
grep -h "name = '" $TOOLS/models/ALP_linear_UFO/particles.py 2>/dev/null | head -40 | sed 's/^/  particle: /' || true

echo "== Delphes IDEA cards (winter2023) =="
for c in card_IDEA.tcl edm4hep_IDEA.tcl; do
  [ -f $TOOLS/cards/$c ] || curl -sSL -o $TOOLS/cards/$c {CARDS_URL}/$c
done
ls -l $TOOLS/cards
command -v DelphesPythia8_EDM4HEP && echo "Delphes + Pythia8 ready."
echo "TOOLS READY"
"""


def mg_script(o: GenOptions, sample: str, mass: float | None, model_dir: str, seed: int) -> str:
    beam = o.ecm / 2
    if o.process == "alp":
        head = f"""import model {model_dir}/{o.model}
generate e+ e- > a {o.alp_name}, {o.alp_name} > a a"""
        params = f"""set param_card mass {ALP_PDG} {mass}
set param_card decay {ALP_PDG} auto
set draa 0.0"""
    else:
        head = """import model sm
generate e+ e- > a a a"""
        params = "set draa 0.0"
    return f"""# MadGraph commands for {sample}
set automatic_html_opening False
set auto_update 0
{head}
output mg -f
launch mg -n run_01
shower=OFF
detector=OFF
analysis=OFF
madspin=OFF
done
set nevents {int(o.events)}
set iseed {seed}
set lpp1 0
set lpp2 0
set ebeam1 {beam}
set ebeam2 {beam}
set ea {o.min_photon_e}
set etaa {o.max_photon_eta}
{params}
done
"""


def pythia_card(o: GenOptions, seed: int) -> str:
    return f"""! Pythia8 settings: read MadGraph's LHE file, add FCC-ee beam spot, then Delphes
Main:numberOfEvents = {int(o.events)}
Main:timesAllowErrors = 10
Random:setSeed = on
Random:seed = {seed}
Beams:frameType = 4
Beams:LHEF = events.lhe
Beams:allowVertexSpread = on
Beams:sigmaVertexX = 5.96e-3
Beams:sigmaVertexY = 23.8E-6
Beams:sigmaVertexZ = 0.397
Beams:sigmaTime = 10.89
PartonLevel:ISR = off
PartonLevel:FSR = on
Next:numberCount = 1000
"""


def job_script(tools: str, key4hep: str) -> str:
    return f"""#!/bin/bash
# Runs MadGraph, then Pythia8 + Delphes(IDEA) -> EDM4hep, in this folder.
set -e
cd "$(dirname "$0")"
{key4hep}
MG=$(cat {tools}/mg5_path)
echo "== MadGraph: $MG =="
"$MG" mg_proc.mg5 > madgraph.log 2>&1 || {{ tail -50 madgraph.log; exit 1; }}
tail -5 madgraph.log
LHE=$(ls mg/Events/run_01/*.lhe.gz | head -1)
gunzip -c "$LHE" > events.lhe
XS=$(grep -m1 "Integrated weight (pb)" events.lhe | awk '{{print $NF}}')
echo "cross_section_pb=$XS" | tee xsec.txt
echo "== Pythia8 + Delphes IDEA =="
rm -f events_edm4hep.root
DelphesPythia8_EDM4HEP {tools}/cards/card_IDEA.tcl {tools}/cards/edm4hep_IDEA.tcl pythia.cmd events_edm4hep.root \\
  > delphes.log 2>&1 || {{ tail -50 delphes.log; exit 1; }}
tail -3 delphes.log
rm -f events.lhe
ls -l events_edm4hep.root
echo "SAMPLE READY"
"""


# --------------------------------------------------------------------------
# Registry of generated samples (kept on this computer)
# --------------------------------------------------------------------------
class Registry:
    def __init__(self, folder: Path):
        self.file = folder / "generated.json"

    def load(self) -> list[dict]:
        if not self.file.exists():
            return []
        try:
            return json.loads(self.file.read_text())
        except json.JSONDecodeError:
            return []

    def save(self, rows: list[dict]) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(rows, indent=2))

    def upsert(self, row: dict) -> None:
        rows = [r for r in self.load() if r["name"] != row["name"]]
        rows.insert(0, row)
        self.save(rows)

    def update(self, name: str, **changes) -> None:
        rows = self.load()
        for r in rows:
            if r["name"] == name:
                r.update(changes)
        self.save(rows)


async def prepare_sample(remote: Remote, o: GenOptions, sample: str, mass: float | None, seed: int) -> str:
    """Write all files for one sample on lxplus; return its folder (relative to ~)."""
    s = remote.settings
    tools = f"$HOME/{s.remote_workdir}/tools"
    folder = f"{s.remote_workdir}/gen/{sample}"
    release = f" -r {shlex.quote(s.key4hep_release)}" if s.key4hep_release else ""
    await remote.upload_text(f"{folder}/mg_proc.mg5", mg_script(o, sample, mass, f"{tools}/models", seed))
    await remote.upload_text(f"{folder}/pythia.cmd", pythia_card(o, seed))
    await remote.upload_text(f"{folder}/run.sh",
                             job_script(tools, f"source {shlex.quote(s.key4hep_setup)}{release}"))
    await remote.run(f"chmod +x {folder}/run.sh")
    return folder


def new_record(o: GenOptions, sample: str, mass: float | None, folder: str, mode: str) -> dict:
    return {"name": sample, "process": o.process, "mass": mass, "ecm": o.ecm, "events": int(o.events),
            "folder": folder, "mode": mode, "status": "queued", "xsec_pb": None,
            "created": datetime.now().strftime("%d %b %H:%M")}


async def read_xsec(remote: Remote, folder: str) -> float | None:
    try:
        out = await remote.run(f"cat {folder}/xsec.txt 2>/dev/null || true")
    except RemoteError:
        return None
    m = re.search(r"cross_section_pb=([0-9.eE+-]+)", out)
    return float(m.group(1)) if m else None


async def sample_ready(remote: Remote, folder: str) -> bool:
    out = await remote.run(f"test -s {folder}/events_edm4hep.root && echo yes || echo no")
    return out.strip().endswith("yes")

