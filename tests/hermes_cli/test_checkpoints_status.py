import argparse
import subprocess

from agent.checkpoints.manager import _store_path
from agent.checkpoints.pruning import GC_PENDING_NAME
from hermes_cli.checkpoints import cmd_status


def test_status_reports_pending_gc_without_consuming_the_marker(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    store = _store_path(tmp_path / "checkpoints")
    marker = store / GC_PENDING_NAME

    def status():
        assert cmd_status(argparse.Namespace()) == 0
        return capsys.readouterr().out.splitlines()

    pending = "Garbage collection pending."
    assert pending not in status()
    assert not store.parent.exists()
    subprocess.run(["git", "init", "--bare", str(store)], check=True, capture_output=True)
    assert pending not in status()
    marker.touch()
    assert pending in status()
    assert marker.exists()
    marker.unlink()
    assert pending not in status()
