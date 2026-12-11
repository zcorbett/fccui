# fccui: a web UI for FCC-ee analysis

A small Python app that runs on your own computer (WSL2 is fine), opens in your
browser, and drives the FCC software on **lxplus** over SSH. You don't need
ROOT or Key4hep installed locally.

```
your browser ──> fccui (Python, on your PC) ──ssh──> lxplus: Key4hep from CVMFS
                                                      fccanalysis, k4run, ddsim
                                                      samples on EOS
        plots <── result ROOT files copied back <─────┘
```

## Set up and start (in WSL)

```bash
git clone https://github.com/zcorbett/fccui.git
cd fccui
./run.sh
```

`run.sh` creates a private Python environment (`.venv`) the first time,
installs or updates the packages when `requirements.txt` changes, and starts
the app. Use it every time; after a `git pull` it picks up new packages itself.
(If it says it can't create the environment: `sudo apt install python3-venv python3-full`.)

Then open <http://localhost:8080> in your Windows browser.

1. **Connect**: enter your CERN username, press *Save*, copy the login command
   into a WSL terminal and log in (password + 2FA once). The ring at the top
   turns cyan. The login lasts 10 hours.
2. **Terminal**: a full interactive shell on lxplus (or on your own WSL) in the
   page: `cd`, `vim`, `root`, Tab completion. *Load Key4hep* sets up the software.
3. **Samples**: browse and filter the central FCC-ee samples; click one for its
   files, event count and cross-section, then send it to the Inspector, the
   Z → μμ analysis or the Builder.
4. **Inspector**: look inside an EDM4hep file with `podio-dump`: collections,
   their types and sizes, and the objects in any event.
5. **Z → μμ**: run the dimuon analysis on lxplus, fit the Z peak (mass, width,
   resolution), keep a history of runs and compare them on one plot.
6. **Builder**: histogram any variable (p, pT, E, θ, η, φ, mass, charge,
   multiplicity, pair mass) of muons, electrons, photons, jets, all particles or
   missing energy, from one or many samples, with cuts. Overlay, normalise, or
   stack scaled to a luminosity.
7. **Generate**: make your own EDM4hep samples. MadGraph (with the public
   ALP model) → Pythia8 → Delphes with the winter2023 IDEA card, one sample per
   ALP mass, on HTCondor or a quick test on lxplus. *Prepare tools* once first.
8. **ALP search**: e⁺e⁻ → γa, a → γγ. Exactly three photons, best photon
   pairing for each mass hypothesis, diphoton mass for signal vs γγγ background,
   expected significance and 95% CL coupling reach per mass (CSV download).
9. **Jobs**: send full-sample runs to CERN's HTCondor batch system, follow
   them, read their output and fetch the results straight into the Builder.
10. **Files**: browse your lxplus work folder, read scripts and logs, and plot
   any histogram in a ROOT file.

Every plot has the same controls: overlay / normalise / stack, step / filled /
points / bars, rebinning, error bars, log axes, ranges, titles and labels,
colour palettes (including colour-blind safe), statistics box, peak fit,
light theme for papers, and size. **⬇** downloads it as PNG, PDF or SVG, or the
bins as **CSV** (bin edges, centre, counts and errors per series) for your own
plotting in Python, Excel or anything else.

## The pieces, in one line each

| Piece | What it is |
|---|---|
| **lxplus** | CERN's shared Linux login machines. |
| **CVMFS** | Read-only software filesystem (`/cvmfs`) that serves Key4hep to lxplus. |
| **Key4hep** | The whole FCC software stack, loaded with `source /cvmfs/sw.hsf.org/key4hep/setup.sh`. |
| **EDM4hep** | The event data format: ROOT files with collections like `Muon`, `ReconstructedParticles`. |
| **Delphes** | Fast, parametrised detector simulation. Most physics samples use it. |
| **ddsim** | Full Geant4 detector simulation. Slow but detailed. |
| **k4run** | Runs Gaudi processing jobs (reconstruction, Delphes on generator files, …). |
| **FCCAnalyses** | Python front end on ROOT RDataFrame: `fccanalysis run` (select + histogram), `final` (cuts/tables), `plots`. |
| **EOS** | CERN's disk storage, where the sample files live. |

## Code map

| File | Role |
|---|---|
| `main.py` | Starts the app. |
| `fccui/app.py` | Page layout, Connect / Terminal / Samples panels (NiceGUI). |
| `fccui/panels/` | Inspector, Z → μμ, Builder, Jobs and Files panels. |
| `fccui/plotstudio.py` | The plot component: every control and every download format. |
| `fccui/analyses/builder.py` | Writes FCCAnalyses scripts for the Builder. |
| `fccui/jobs.py` | HTCondor submission and status. |
| `fccui/common.py` | Settings, lxplus connection and helpers shared by panels. |
| `fccui/theme.py` | The dark HUD look: colours, fonts, glow effects, plot style. |
| `fccui/terminal.py` | The in-page terminal: runs `ssh -tt` in a pseudo-terminal (pty) and wires it to xterm.js. |
| `fccui/remote.py` | SSH: login sharing, running commands, copying files. |
| `fccui/analyses/zmumu.py` | Writes the FCCAnalyses script for Z → μμ. |
| `fccui/plotting.py` | Reads ROOT histograms with `uproot`, draws them with matplotlib, fits the Z peak with scipy. |
| `fccui/history.py` | Keeps the list of past runs (`~/fccui-results/zmumu/history.json`). |
| `fccui/config.py` | Settings, saved in `~/.config/fccui/settings.json`. |
| `tests/` | Clicks through the UI against a fake lxplus (`pip install -r requirements-dev.txt; pytest`). |

## Notes

- The Terminal panel needs Linux (WSL is fine); it won't run from native Windows Python.

- The default Key4hep release is `2024-03-10`, which reads the `winter2023`
  Delphes samples (pre-EDM4hep-1.0 format). Change it on the Connect tab if
  you move to newer samples.
- Scripts and outputs on lxplus go to `~/fccui-work/`.
