# Build through scripts/build_macos.py; collect only explicit, public resources.
from pathlib import Path
import os
import tomllib

root = Path(SPECPATH).parent.parent
version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
notices = Path(os.environ["XDEP_NOTICES_PATH"])
a = Analysis(
    [str(root / "packaging/macos/entry.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[
        (str(root / "xdep/resources/connections.example"), "xdep/resources"),
        (str(notices), "xdep/resources"),
    ],
    hiddenimports=["_cffi_backend"],
    hookspath=[],
    excludes=["pytest", "tests", "xdep.demo", "tkinter"],
    noarchive=False,
)
for target, source, kind in a.datas:
    if Path(target).name in {".env", "repositories.json", "known_hosts", "profiles.json", "settings.ini"}:
        raise SystemExit("Refusing to bundle personal settings: " + Path(target).name)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name="XDep",
    debug=False, strip=False, upx=False, console=False,
    argv_emulation=False,
    target_arch=os.environ.get("XDEP_TARGET_ARCH"),
    codesign_identity=os.environ.get("XDEP_CODESIGN_IDENTITY") or None,
)
collection = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="XDep")
app = BUNDLE(
    collection, name="XDep.app", bundle_identifier="com.xdep.desktop",
    info_plist={
        "CFBundleName": "XDep", "CFBundleDisplayName": "XDep",
        "CFBundleShortVersionString": version, "CFBundleVersion": version,
        "LSMinimumSystemVersion": "14.0", "NSHighResolutionCapable": True,
    },
)
