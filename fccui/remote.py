"""Run commands on lxplus over SSH.

How the login works
-------------------
lxplus asks for your password (and, depending on your account, a 2FA code).
A web app can't sensibly type those for you, so we use an OpenSSH feature
called *connection sharing* (ControlMaster):

1. You run one `ssh` command yourself in a WSL terminal (the UI shows it).
   It asks for your password/2FA once, then stays in the background.
2. Every command the UI sends afterwards reuses that open connection
   through a small socket file, so nothing asks for a password again.

The shared connection lasts `PERSIST` (10 hours) or until you press Disconnect.
"""
from __future__ import annotations

import asyncio
import re
import shlex
from pathlib import Path
from typing import Awaitable, Callable

from .config import Settings

# %C is a hash of user+host+port, which keeps the socket path short.
CONTROL_PATH = str(Path.home() / ".ssh" / "fccui-%C")
PERSIST = "10h"

LineCallback = Callable[[str], Awaitable[None] | None]


class RemoteError(RuntimeError):
    pass


class Remote:
    def __init__(self, settings: Settings):
        self.settings = settings

    # ---- the SSH command line ------------------------------------------------
    def _ssh_base(self) -> list[str]:
        return [
            "ssh",
            "-o", f"ControlPath={CONTROL_PATH}",
            "-o", "ControlMaster=no",   # only reuse; never open a new login
            "-o", "BatchMode=yes",      # never prompt for a password
            self.settings.target,
        ]

    def login_command(self) -> str:
        """The command the user runs once in a terminal to log in."""
        return (
            f"mkdir -p ~/.ssh && ssh -o ControlMaster=yes "
            f"-o ControlPath='{CONTROL_PATH}' -o ControlPersist={PERSIST} "
            f"-fN {self.settings.target}"
        )

    # ---- connection state ----------------------------------------------------
    async def is_connected(self) -> bool:
        if not self.settings.username:
            return False
        proc = await asyncio.create_subprocess_exec(
            "ssh", "-o", f"ControlPath={CONTROL_PATH}", "-O", "check",
            self.settings.target,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        return await proc.wait() == 0

    async def disconnect(self) -> None:
        proc = await asyncio.create_subprocess_exec(
            "ssh", "-o", f"ControlPath={CONTROL_PATH}", "-O", "exit",
            self.settings.target,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.wait()

    # ---- running things ------------------------------------------------------
    def key4hep_prefix(self) -> str:
        """Shell text that loads the FCC software stack before a command."""
        s = self.settings
        release = f" -r {shlex.quote(s.key4hep_release)}" if s.key4hep_release else ""
        return f"source {shlex.quote(s.key4hep_setup)}{release} > /dev/null"

    def wrap(self, command: str, key4hep: bool = False, cwd: str | None = None) -> str:
        """Build the full shell line that runs on lxplus."""
        parts = []
        if cwd:
            parts.append(f"mkdir -p {cwd} && cd {cwd}")
        if key4hep:
            parts.append(self.key4hep_prefix())
        parts.append(command)
        return "bash -c " + shlex.quote(" && ".join(parts))

    async def stream(self, command: str, on_line: LineCallback,
                     key4hep: bool = False, cwd: str | None = None) -> int:
        """Run a command on lxplus, calling on_line for each line of output.

        Returns the exit code (0 means success).
        """
        full = self.wrap(command, key4hep=key4hep, cwd=cwd)
        proc = await asyncio.create_subprocess_exec(
            *self._ssh_base(), full,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        assert proc.stdout is not None
        async for raw in proc.stdout:
            result = on_line(raw.decode(errors="replace").rstrip("\n"))
            if asyncio.iscoroutine(result):
                await result
        return await proc.wait()

    async def run(self, command: str, key4hep: bool = False,
                  cwd: str | None = None) -> str:
        """Run a command and return its output; raise RemoteError if it fails."""
        lines: list[str] = []
        code = await self.stream(command, lines.append, key4hep=key4hep, cwd=cwd)
        out = "\n".join(lines)
        if code != 0:
            raise RemoteError(f"exit code {code}:\n{out[-2000:]}")
        return out

    async def upload_text(self, remote_path: str, text: str) -> None:
        """Write a text file on lxplus (used for the generated analysis scripts)."""
        directory = str(Path(remote_path).parent)
        cmd = "bash -c " + shlex.quote(
            f"mkdir -p {directory} && cat > {remote_path}")
        proc = await asyncio.create_subprocess_exec(
            *self._ssh_base(), cmd,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await proc.communicate(text.encode())
        if proc.returncode != 0:
            raise RemoteError(out.decode(errors="replace"))

    async def download(self, remote_path: str, local_path: Path) -> Path:
        """Copy a file from lxplus to this computer."""
        cmd = "cat " + shlex.quote(remote_path)
        proc = await asyncio.create_subprocess_exec(
            *self._ssh_base(), cmd,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        data, err = await proc.communicate()
        if proc.returncode != 0:
            raise RemoteError(err.decode(errors="replace"))
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(data)
        return local_path

    async def list_samples(self) -> list[str]:
        """List centrally produced samples for the configured production tag.

        FCCAnalyses finds samples through YAML files in the folders named by
        the FCCDICTSDIR variable, which Key4hep sets. One sub-folder per sample.
        """
        tag = self.settings.prod_tag.strip("/")
        cmd = ('for d in ${FCCDICTSDIR//:/ }; do '
               f'ls -1 "$d/yaml/{tag}" 2>/dev/null; done | sort -u')
        out = await self.run(cmd, key4hep=True)
        # Keep only lines that look like sample names (drops setup chatter).
        return [ln for ln in out.splitlines() if re.fullmatch(r"[A-Za-z0-9_.-]+", ln)]

    async def list_files(self, folder: str, depth: int = 4) -> list[dict]:
        """List files under a folder on lxplus: path, size in bytes, modified time."""
        cmd = (f"cd {shlex.quote(folder)} 2>/dev/null && find . -maxdepth {int(depth)} -type f "
               "-printf '%P\\t%s\\t%TY-%Tm-%Td %TH:%TM\\n' | sort")
        out = await self.run(cmd)
        rows = []
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) == 3 and parts[1].isdigit():
                rows.append({"path": parts[0], "size": int(parts[1]), "modified": parts[2]})
        return rows

    async def read_text(self, remote_path: str, max_bytes: int = 200_000) -> str:
        """Read the start of a text file on lxplus."""
        return await self.run(f"head -c {int(max_bytes)} {shlex.quote(remote_path)}")

    async def run_python(self, code: str, key4hep: bool = True) -> str:
        """Run a short Python snippet on lxplus (inside Key4hep, which has yaml, ROOT, ...)."""
        return await self.run("python3 -c " + shlex.quote(code), key4hep=key4hep)

    async def sample_info(self, sample: str) -> dict:
        """Files, event counts and cross section of a central sample.

        Reads the same catalogue FCCAnalyses uses: a merge.yaml per sample
        (file list + events per file) and the process dictionary JSON.
        """
        import json as _json
        code = f'''
import os, json, yaml
tag, name, pd = {self.settings.prod_tag.strip("/")!r}, {sample!r}, {self.settings.proc_dict!r}
dirs = os.environ.get("FCCDICTSDIR", "").split(":")
out = {{"name": name, "files": [], "events": []}}
for d in dirs:
    p = os.path.join(d, "yaml", tag, name, "merge.yaml")
    if os.path.isfile(p):
        m = yaml.safe_load(open(p))["merge"]
        out["files"] = [m["outdir"] + f[0] for f in m["outfiles"]]
        out["events"] = [f[1] for f in m["outfiles"]]
        break
for d in dirs:
    p = os.path.join(d, pd)
    if os.path.isfile(p):
        out["proc"] = json.load(open(p)).get(name, {{}})
        break
print("@@JSON@@" + json.dumps(out))
'''
        text = await self.run_python(code)
        marker = text.rfind("@@JSON@@")
        if marker < 0:
            raise RemoteError(text[-2000:])
        return _json.loads(text[marker + 8:].splitlines()[0])
