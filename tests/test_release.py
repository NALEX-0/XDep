from pathlib import Path
import importlib.util
import pytest
from xdep.paths import AppPaths
from xdep.credentials import load_connections, read_values
from xdep.repositories import RepositoryStore


def test_frozen_paths_ignore_bundle_settings_and_never_overwrite_user_config(tmp_path):
    bundle = tmp_path / "XDep.app"
    bundle.mkdir()
    private = "DO_NOT_SHIP_PERSONAL_CONFIGURATION"
    (bundle / ".env").write_text(private)
    (bundle / "repositories.json").write_text(private)
    settings = tmp_path / "Application Support" / "XDep"
    paths = AppPaths.choose(settings, bundle, packaged=True)
    paths.initialize()
    assert paths.connections == settings / ".env"
    assert paths.repositories == settings / "repositories.json"
    assert private not in paths.connections.read_text()
    assert load_connections(paths.connections, allow_empty=True) == []
    paths.connections.write_text("# User settings\n")
    paths.initialize()
    assert paths.connections.read_text() == "# User settings\n"
    assert not paths.repositories.exists()
    assert (bundle / ".env").read_text() == private


def test_development_keeps_project_settings(tmp_path):
    paths = AppPaths.choose(tmp_path / "appdata", tmp_path / "project", packaged=False)
    paths.initialize()
    assert paths.connections == tmp_path / "project/.env"
    assert paths.repositories == tmp_path / "project/repositories.json"
    assert not paths.config_dir.exists()


def test_connections_editing_does_not_require_git(tmp_path, monkeypatch):
    def no_git():
        raise ValueError("Git is not installed")
    monkeypatch.setattr("xdep.credentials.git_executable", no_git)
    env = tmp_path / ".env"
    env.write_text("# Empty initial settings\n")
    assert read_values(env) == {}
    assert load_connections(env, allow_empty=True) == []


def builder():
    spec = importlib.util.spec_from_file_location("xdep_builder", Path(__file__).parents[1] / "scripts/build_macos.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("filename", [".env", ".env.production", "repositories.json", "known_hosts"])
def test_bundle_audit_rejects_personal_files(tmp_path, filename):
    app = tmp_path / "XDep.app"
    app.mkdir()
    (app / filename).write_text("private")
    with pytest.raises(ValueError, match="Personal settings"):
        builder().audit_bundle(app)


def test_bundle_audit_rejects_external_symlinks(tmp_path):
    app = tmp_path / "XDep.app"
    app.mkdir()
    (app / "settings").symlink_to(tmp_path / "outside")
    with pytest.raises(ValueError, match="outside"):
        builder().audit_bundle(app)


def test_notarization_requires_an_apple_signing_identity():
    with pytest.raises(SystemExit):
        builder().options(["--notary-profile", "test-profile"])
    with pytest.raises(SystemExit):
        builder().options(["--sign-identity", "-"])
