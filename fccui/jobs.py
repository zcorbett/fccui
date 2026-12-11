"""Batch jobs on CERN's HTCondor cluster.

Running on lxplus directly is fine for small fractions of a sample. For a
full sample, the polite (and faster) way is the batch system: lxplus hands
the job to a worker machine, and you collect the output when it is done.

* `condor_submit job.sub` queues a job and prints its *cluster id*.
* `condor_q <id>` shows queued/running jobs; `condor_history <id>` finished ones.
* `+JobFlavour` picks the maximum run time: espresso 20 min, microcentury 1 h,
  longlunch 2 h, workday 8 h, tomorrow 1 day.

Job files live on lxplus under ~/<work folder>/jobs/<job id>/.
"""
from __future__ import annotations

import json
import re
import shlex
from datetime import datetime
from pathlib import Path

from fccui.remote import Remote, RemoteError

FLAVOURS = ["espresso", "microcentury", "longlunch", "workday", "tomorrow"]
STATUS = {"1": "idle", "2": "running", "3": "removed", "4": "completed", "5": "held",
          "6": "transferring", "7": "suspended"}


class JobStore:
    """Local record of submitted jobs (~/fccui-results/jobs.json)."""

    def __init__(self, folder: Path):
        self.file = folder / "jobs.json"

    def load(self) -> list[dict]:
        if not self.file.exists():
            return []
        try:
            return json.loads(self.file.read_text())
        except json.JSONDecodeError:
            return []

    def save(self, jobs: list[dict]) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(jobs, indent=2))

    def add(self, job: dict) -> None:
        jobs = self.load()
        jobs.insert(0, job)
        self.save(jobs)

    def update(self, job_id: str, **changes) -> None:
        jobs = self.load()
        for j in jobs:
            if j["id"] == job_id:
                j.update(changes)
        self.save(jobs)


async def submit(remote: Remote, name: str, script_text: str, outputs: list[str],
                 flavour: str = "longlunch", cpus: int = 4) -> dict:
    s = remote.settings
    job_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + re.sub(r"\W+", "_", name)[:30]
    rel_dir = f"{s.remote_workdir}/jobs/{job_id}"
    release = f" -r {shlex.quote(s.key4hep_release)}" if s.key4hep_release else ""
    job_sh = f"""#!/bin/bash
# Runs on an HTCondor worker node.
set -e
source {shlex.quote(s.key4hep_setup)}{release}
cd "$(dirname "$0")"
fccanalysis run analysis.py
"""
    await remote.upload_text(f"{rel_dir}/analysis.py", script_text)
    await remote.upload_text(f"{rel_dir}/job.sh", job_sh)
    absdir = (await remote.run(f"cd {rel_dir} && chmod +x job.sh && pwd")).strip().splitlines()[-1]
    sub = f"""universe     = vanilla
executable   = {absdir}/job.sh
initialdir   = {absdir}
output       = job.out
error        = job.err
log          = job.log
request_cpus = {int(cpus)}
+JobFlavour  = "{flavour}"
queue
"""
    await remote.upload_text(f"{rel_dir}/job.sub", sub)
    out = await remote.run(f"cd {rel_dir} && condor_submit job.sub")
    m = re.search(r"submitted to cluster (\d+)", out)
    if not m:
        raise RemoteError(f"condor_submit did not return a cluster id:\n{out}")
    return {"id": job_id, "cluster": m.group(1), "name": name, "dir": rel_dir,
            "outputs": outputs, "flavour": flavour,
            "submitted": datetime.now().strftime("%d %b %H:%M"), "status": "idle"}


async def submit_folder(remote: Remote, rel_dir: str, name: str, executable: str = "run.sh",
                        flavour: str = "longlunch", cpus: int = 1) -> dict:
    """Queue an already-prepared folder on lxplus whose `executable` does the work."""
    absdir = (await remote.run(f"cd {rel_dir} && pwd")).strip().splitlines()[-1]
    sub = f"""universe     = vanilla
executable   = {absdir}/{executable}
initialdir   = {absdir}
output       = job.out
error        = job.err
log          = job.log
request_cpus = {int(cpus)}
+JobFlavour  = "{flavour}"
queue
"""
    await remote.upload_text(f"{rel_dir}/job.sub", sub)
    out = await remote.run(f"cd {rel_dir} && condor_submit job.sub")
    m = re.search(r"submitted to cluster (\d+)", out)
    if not m:
        raise RemoteError(f"condor_submit did not return a cluster id:\n{out}")
    return {"id": datetime.now().strftime("%Y%m%d-%H%M%S-") + name, "cluster": m.group(1), "name": name,
            "dir": rel_dir, "outputs": [], "flavour": flavour,
            "submitted": datetime.now().strftime("%d %b %H:%M"), "status": "idle"}


async def status(remote: Remote, cluster: str) -> str:
    out = await remote.run(f"condor_q {cluster} -af JobStatus 2>/dev/null; "
                           f"echo '--'; condor_history {cluster} -limit 1 -af JobStatus ExitCode 2>/dev/null || true")
    live, _, hist = out.partition("--")
    live = live.strip().split()
    if live:
        return STATUS.get(live[0], live[0])
    hist = hist.strip().split()
    if hist:
        st = STATUS.get(hist[0], hist[0])
        if st == "completed" and len(hist) > 1 and hist[1] not in ("0", "undefined"):
            return f"failed (exit {hist[1]})"
        return st
    return "unknown"


async def cancel(remote: Remote, cluster: str) -> None:
    await remote.run(f"condor_rm {cluster}")
