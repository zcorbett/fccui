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

1. **Connect**: enter your CERN username, press *Save settings*, copy the
   login command into a WSL terminal and log in (password + 2FA once). The
   badge at the top turns green. The login lasts 10 hours.
2. **Terminal**: a full interactive shell on lxplus (or on your own WSL),
   right in the page. Anything you'd type in WSL works here: `cd`, `vim`,
   `root`, Tab completion. The *Load Key4hep* button sets up the FCC software.
3. **Samples**: browse the centrally produced FCC-ee samples.
4. **Z → μμ**: press *Run on lxplus*. The app writes an FCCAnalyses script,
   runs it on lxplus, copies the result back, draws the dimuon mass peak and
   fits it (Breit-Wigner ⊗ Gaussian) for the Z mass, width and resolution.
   Every run is kept in a history table; click a row to bring it back.
5. **Files**: browse your lxplus work folder. Text files open in place; ROOT
   files are copied here and any histogram inside can be drawn.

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
| `fccui/app.py` | The web pages (NiceGUI). |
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
