"""Click through the other panels against the fake lxplus."""
import asyncio
import json
import os
from pathlib import Path

import pytest
from nicegui import ui
from nicegui.testing import User

pytest_plugins = ["nicegui.testing.user_plugin"]
FAKE = Path(__file__).parent / "fake_lxplus"


@pytest.fixture
def fake_env(tmp_path, monkeypatch):
    remote_home = tmp_path / "remote"
    remote_home.mkdir()
    monkeypatch.setenv("PATH", f"{FAKE / 'bin'}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_HOME", str(remote_home))
    return tmp_path


def configure(tmp_path):
    from fccui import common
    common.settings.username = "tester"
    common.settings.key4hep_setup = str(FAKE / "setup.sh")
    common.settings.local_results = str(tmp_path / "results")


async def wait_for(pred, timeout=15):
    for _ in range(int(timeout * 10)):
        if pred():
            return True
        await asyncio.sleep(0.1)
    return False


async def test_samples_and_inspector(user: User, fake_env):
    configure(fake_env)
    await user.open("/")
    user.find("Samples").click()
    user.find(kind=ui.button, content="Scan").click()
    await user.should_see("p8_ee_Zmumu_ecm91")
    user.find("Inspector").click()
    from fccui.common import remote
    info = await remote.sample_info("p8_ee_Zmumu_ecm91")
    assert len(info["files"]) == 2 and info["proc"]["crossSection"] == pytest.approx(1462.09)


async def test_builder_run_and_batch(user: User, fake_env):
    configure(fake_env)
    await user.open("/")
    user.find("Builder").click()
    user.find(kind=ui.button, content="Run now").click()
    hist = fake_env / "results" / "builder" / "history.json"
    assert await wait_for(hist.exists)
    rec = json.loads(hist.read_text())[0]
    assert rec["hist"] == "Muon_p" and all(Path(f).exists() for f in rec["files"].values())
    user.find(kind=ui.button, content="Send to batch").click()
    jobs_file = fake_env / "results" / "jobs.json"
    assert await wait_for(jobs_file.exists)
    job = json.loads(jobs_file.read_text())[0]
    assert job["cluster"] == "4242"


def test_csv_and_rebin():
    import numpy as np
    from fccui import plotting
    h = plotting.Hist("x", "", "", "", np.linspace(0, 10, 11), np.arange(10.0))
    r = plotting.rebin(h, 2)
    assert list(r.counts) == [1, 5, 9, 13, 17] and len(r.edges) == 6
    csv = plotting.to_csv([("a", r)]).splitlines()
    assert csv[0] == "bin_low,bin_high,bin_center,a_count,a_error" and len(csv) == 6
