"""A small record of past runs, kept next to the results on this computer."""
from __future__ import annotations

import json
from pathlib import Path


class History:
    def __init__(self, folder: Path):
        self.folder = folder
        self.file = folder / "history.json"

    def load(self) -> list[dict]:
        if not self.file.exists():
            return []
        try:
            return json.loads(self.file.read_text())
        except json.JSONDecodeError:
            return []

    def add(self, record: dict) -> None:
        runs = self.load()
        runs.insert(0, record)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(runs[:200], indent=2))
