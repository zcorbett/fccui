"""Generate ALP signal + background with the fake tools, then run the ALP search."""
import json
import os
from pathlib import Path

import pytest
from nicegui import ui
from nicegui.testing import User

from tests.test_panels import FAKE, configure, wait_for

pytest_plugins = ["nicegui.testing.user_plugin"]


@pytest.fixture
def fake_env(tmp_path, monkeypatch):
    remote_home = tmp_path / "remote"
    tools = remote_home / "fccui-work" / "tools"
    tools.mkdir(parents=True)
    (tools / "mg5_path").write_text(str(FAKE / "bin" / "mg5_aMC"))
    monkeypatch.setenv("PATH", f"{FAKE / 'bin'}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_HOME", str(remote_home))
    return tmp_path


async def test_generate_and_search(user: User, fake_env):
    configure(fake_env)
    from fccui import generation as gen
    from fccui.common import remote, results_dir

    await user.open("/")
    user.find("Generate").click()
    user.find(kind=ui.button, content="Quick test here (first sample)").click()
    reg = results_dir("generated.json")
    assert await wait_for(lambda: reg.exists() and json.loads(reg.read_text())[0]["status"] == "ready")
    sig = json.loads(reg.read_text())[0]
    assert sig["name"].startswith("mg_ee_alp_m5_") and sig["xsec_pb"] == pytest.approx(0.0123)

    # background, through the same functions the panel uses
    o = gen.GenOptions(process="aaa")
    name, mass = o.sample_names()[0]
    folder = await gen.prepare_sample(remote, o, name, mass, 7)
    assert await remote.stream(f"bash {folder}/run.sh", print) == 0
    rec = gen.new_record(o, name, mass, folder, "here")
    rec.update(status="ready", xsec_pb=await gen.read_xsec(remote, folder))
    gen.Registry(results_dir()).upsert(rec)
    assert rec["xsec_pb"] == pytest.approx(9.5)

    user.find("ALP search").click()
    user.find(kind=ui.button, content="Reload list").click()
    user.find(kind=ui.button, content="Run analysis").click()
    assert await wait_for(lambda: any(results_dir("alp").glob("*/mg_ee_aaa_*.root")) if results_dir("alp").exists() else False)
    await user.should_see("Expected reach")
    table = [t for t in user.find(ui.table).elements if any(c["name"] == "c" for c in t.columns)][0]
    assert await wait_for(lambda: len(table.rows) == 1)
    row = table.rows[0]
    assert row["mass"] == "5" and float(row["s"]) > 0 and float(row["b"]) > 0


def test_mg_script_alp():
    from fccui import generation as gen
    o = gen.GenOptions(masses="10")
    txt = gen.mg_script(o, "x", 10.0, "/m", 3)
    assert "generate e+ e- > a ax, ax > a a" in txt and "set param_card mass 9000005 10.0" in txt
    assert "set ebeam1 45.594" in txt


def test_reach_math():
    from fccui.analyses import alp
    assert alp.z_asimov(10, 100) == pytest.approx(0.98399, rel=1e-4)
    need = alp.s_needed(100)
    assert alp.z_asimov(need, 100) == pytest.approx(1.645, rel=1e-3)
