"""Frozen app entry point, including an explicit offline diagnostic mode."""
import argparse
import json
from pathlib import Path
import sys
import tempfile


def self_test(report):
    import subprocess
    from threading import Event
    import paramiko
    from PySide6.QtWidgets import QApplication, QLabel
    from . import __version__
    from .paths import AppPaths
    from .git import git_executable, scan, Change
    from .profiles import Profile
    from .transfer import LocalRemote, deploy
    result = {"version": __version__, "frozen": bool(getattr(sys, "frozen", False)), "network_used": False}
    try:
        app = QApplication.instance() or QApplication(["XDep diagnostic"])
        label = QLabel("XDep")
        assert label.text() == "XDep"
        with tempfile.TemporaryDirectory(prefix="xdep-self-test-") as temporary:
            temporary = Path(temporary).resolve()
            paths = AppPaths.choose(temporary / "settings", temporary / "bundle", packaged=True)
            paths.initialize()
            assert paths.connections.exists() and paths.config_dir == temporary / "settings"
            from .credentials import load_connections
            assert load_connections(paths.connections, allow_empty=True) == []
            # Exercise bundled crypto, Git, and transfer dependencies offline.
            assert paramiko.RSAKey.generate(1024).get_bits() == 1024
            repo = temporary / "repo"
            repo.mkdir()
            subprocess.run([git_executable(), "-C", str(repo), "init"], check=True, capture_output=True)
            (repo / "file.txt").write_text("replacement")
            scanned, changes = scan(repo)
            assert scanned == repo and changes[0].path == "file.txt"
            remote = LocalRemote(temporary / "remote")
            remote.mkdirs("/site")
            remote.path("/site/file.txt").write_text("original")
            profile = Profile("Diagnostic", backup_root=str(temporary / "backups"))
            rows = deploy(repo, [Change("file.txt", "?")], profile, remote, Event(), dry_run=False)
            assert rows[0].state == "Uploaded"
            assert Path(rows[0].backup).read_text() == "original"
            assert remote.path("/site/file.txt").read_text() == "replacement"
        result["ok"] = True
    except Exception as exc:
        result.update(ok=False, error=str(exc))
    report.write_text(json.dumps(result, indent=2) + "\n")
    return 0 if result["ok"] else 1


def main():
    if "--self-test" in sys.argv:
        parser = argparse.ArgumentParser(description="Offline XDep bundle check")
        parser.add_argument("--self-test", action="store_true")
        parser.add_argument("--report", type=Path, required=True)
        args = parser.parse_args()
        return self_test(args.report)
    from .app import main as desktop_main
    return desktop_main()


if __name__ == "__main__":
    raise SystemExit(main())
