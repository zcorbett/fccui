"""Click through the Z->mumu tab against a fake lxplus (see tests/fake_lxplus)."""
import os
from pathlib import Path

import pytest
from nicegui.testing import User

pytest_plugins = ["nicegui.testing.user_plugin"]
FAKE = Path(__file__).parent / "fake_lxplus"


@pytest.fixture(autouse=True)
def fake_env(tmp_path, monkeypatch):
    remote_home = tmp_path / "remote"
    remote_home.mkdir()
    monkeypatch.setenv("PATH", f"{FAKE / 'bin'}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_HOME", str(remote_home))
    return tmp_path


async def test_run_zmumu(user: User, fake_env):
    from fccui import app  # imported by main.py already; just adjust settings
    app.settings.username = "tester"
    app.settings.key4hep_setup = str(FAKE / "setup.sh")
    app.settings.local_results = str(fake_env / "results")
    await user.open("/")
    user.find("3. Z → μμ").click()
    user.find("Run on lxplus").click()
    for _ in range(100):
        if (Path(app.settings.local_results) / "zmumu" / "p8_ee_Zmumu_ecm91.root").exists():
            break
        await __import__("asyncio").sleep(0.1)
    await __import__("asyncio").sleep(0.5)
    await user.should_see("muon pairs")
