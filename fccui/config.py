"""Settings for the FCC UI, saved as JSON in ~/.config/fccui/settings.json.

Everything here is something you would otherwise type by hand in a terminal,
for example your CERN username or which Key4hep release to load.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

CONFIG_FILE = Path.home() / ".config" / "fccui" / "settings.json"


@dataclass
class Settings:
    # Your CERN username (the one you use for `ssh <user>@lxplus.cern.ch`).
    username: str = ""
    # lxplus is a pool of machines; this name picks one for you.
    host: str = "lxplus.cern.ch"
    # Key4hep is the whole FCC software stack, served read-only from CVMFS.
    # The winter2023 Delphes samples use the "pre-EDM4hep 1.0" data format,
    # which the 2024-03-10 release still reads. Newer releases need newer samples.
    key4hep_setup: str = "/cvmfs/sw.hsf.org/key4hep/setup.sh"
    key4hep_release: str = "2024-03-10"
    # Folder on lxplus (relative to your home) where the UI writes scripts and outputs.
    remote_workdir: str = "fccui-work"
    # Which central production to use: <collider>/<campaign>/<detector>/
    prod_tag: str = "FCCee/winter2023/IDEA/"
    # The matching process dictionary (cross sections, event counts).
    proc_dict: str = "FCCee_procDict_winter2023_IDEA.json"
    # Folder on this computer where results are copied back to.
    local_results: str = str(Path.home() / "fccui-results")

    @property
    def target(self) -> str:
        return f"{self.username}@{self.host}" if self.username else self.host

    def save(self) -> None:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(asdict(self), indent=2))

    @classmethod
    def load(cls) -> "Settings":
        if not CONFIG_FILE.exists():
            return cls()
        data = json.loads(CONFIG_FILE.read_text())
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})
