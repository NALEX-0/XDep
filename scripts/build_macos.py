#!/usr/bin/env python3
"""Build a private macOS preview or an explicitly signed/notarized release."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {".env", "repositories.json", "known_hosts", "profiles.json", "settings.ini"}


def run(command, **kwargs):
    subprocess.run([str(x) for x in command], check=True, **kwargs)


def audit_bundle(app):
    for path in app.rglob("*"):
        if path.name in FORBIDDEN or path.name.startswith(".env") or path.name in {".git", ".ssh"}:
            raise ValueError("Personal settings found in bundle: " + path.name)
        if path.is_symlink() and not path.resolve().is_relative_to(app.resolve()):
            raise ValueError("Bundle contains a link outside the app: " + str(path.relative_to(app)))


def write_notices(destination):
    from packaging.requirements import Requirement
    names = ["PySide6-Essentials", "shiboken6", "paramiko", "python-dotenv", "pyinstaller"]
    seen, sections = set(), ["XDep third-party notices\nGenerated from installed distribution metadata. Review before publishing.\n"]
    while names:
        name = names.pop()
        dist = metadata.distribution(name)
        canonical = dist.metadata["Name"].lower().replace("_", "-")
        if canonical in seen:
            continue
        seen.add(canonical)
        sections.append(f"\n{'=' * 72}\n{dist.metadata['Name']} {dist.version}\n")
        for field in ("License-Expression", "License", "Home-page", "Project-URL"):
            for value in dist.metadata.get_all(field, []):
                sections.append(f"{field}: {value}\n")
        for item in dist.files or []:
            if item.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")) and ".dist-info" in str(item):
                path = Path(dist.locate_file(item))
                if path.is_file():
                    sections.append(f"\n--- {item.name} ---\n" + path.read_text(errors="replace") + "\n")
        for requirement in dist.requires or []:
            requirement = Requirement(requirement)
            if requirement.marker is None or requirement.marker.evaluate({"extra": ""}):
                names.append(requirement.name)
    python_license = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if python_license.exists():
        sections.append("\nPython license\n" + python_license.read_text())
    destination.write_text("".join(sections))


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def make_zip(app, destination):
    run(["/usr/bin/ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", app, destination])


def notarize(artifact, profile):
    completed = subprocess.run(
        ["xcrun", "notarytool", "submit", str(artifact), "--keychain-profile", profile, "--wait", "--output-format", "json"],
        check=True, capture_output=True, text=True,
    )
    response = json.loads(completed.stdout)
    if response.get("status") != "Accepted":
        raise ValueError("Notarization was not accepted; review the notarytool log for submission " + str(response.get("id")))
    return response["id"]


def options(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--target-arch", choices=["arm64", "x86_64", "universal2"], default=platform.machine())
    parser.add_argument("--sign-identity", help="Developer ID Application identity installed in Keychain")
    parser.add_argument("--notary-profile", help="Existing notarytool Keychain profile; submits the build to Apple")
    parser.add_argument("--dmg", action="store_true", help="Also create an Applications drag-and-drop disk image")
    parser.add_argument("--replace", action="store_true", help="Replace previous generated artifacts of the same name")
    args = parser.parse_args(argv)
    if args.notary_profile and not args.sign_identity:
        parser.error("--notary-profile requires --sign-identity")
    if args.sign_identity and not args.sign_identity.startswith("Developer ID Application:"):
        parser.error("Use an Apple Developer ID Application identity")
    return args


def main(argv=None):
    args = options(argv)
    if sys.platform != "darwin":
        raise SystemExit("macOS builds must run on macOS")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    suffix = "" if args.notary_profile else ("-unnotarized" if args.sign_identity else "-unsigned")
    name = f"XDep-{version}-macos-{args.target_arch}{suffix}"
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    targets = [output / "XDep.app", output / (name + ".zip"), output / (name + ".json"), output / (name + ".sha256")]
    if args.dmg:
        targets.append(output / (name + ".dmg"))
    if not args.replace and any(path.exists() for path in targets):
        raise SystemExit("An output already exists; choose another output directory or use --replace")
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="macos-", dir=build) as temporary:
        temporary = Path(temporary)
        notices = temporary / "THIRD_PARTY_NOTICES.txt"
        write_notices(notices)
        env = os.environ.copy()
        env.update(XDEP_NOTICES_PATH=str(notices), XDEP_TARGET_ARCH=args.target_arch,
                   XDEP_CODESIGN_IDENTITY=args.sign_identity or "",
                   PYINSTALLER_CONFIG_DIR=str(build / "pyinstaller-cache"))
        run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
             "--distpath", temporary / "dist", "--workpath", temporary / "work", ROOT / "packaging/macos/XDep.spec"], env=env)
        app = temporary / "dist/XDep.app"
        audit_bundle(app)
        run(["/usr/bin/codesign", "--verify", "--deep", "--strict", "--verbose=2", app])
        submissions = []
        if args.notary_profile:
            submission = temporary / "notarization.zip"
            make_zip(app, submission)
            submissions.append(notarize(submission, args.notary_profile))
            run(["xcrun", "stapler", "staple", app])
            run(["xcrun", "stapler", "validate", app])
        archive = temporary / (name + ".zip")
        make_zip(app, archive)
        artifacts = [archive]
        if args.dmg:
            staging = temporary / "dmg"
            staging.mkdir()
            shutil.copytree(app, staging / "XDep.app", symlinks=True)
            (staging / "Applications").symlink_to("/Applications")
            disk = temporary / (name + ".dmg")
            run(["/usr/bin/hdiutil", "create", "-volname", "XDep", "-srcfolder", staging, "-format", "UDZO", disk])
            if args.sign_identity:
                run(["/usr/bin/codesign", "--sign", args.sign_identity, "--timestamp", disk])
            if args.notary_profile:
                submissions.append(notarize(disk, args.notary_profile))
                run(["xcrun", "stapler", "staple", disk])
                run(["xcrun", "stapler", "validate", disk])
            artifacts.append(disk)
        manifest = temporary / (name + ".json")
        manifest.write_text(json.dumps({
            "app": "XDep", "version": version, "architecture": args.target_arch,
            "minimum_macos": "14.0", "git_required": True,
            "signing": "developer-id" if args.sign_identity else "ad-hoc",
            "notarized": bool(args.notary_profile), "notarization_submissions": submissions,
        }, indent=2) + "\n")
        artifacts.append(manifest)
        checksums = temporary / (name + ".sha256")
        checksums.write_text("".join(f"{checksum(p)}  {p.name}\n" for p in artifacts))
        for source in [app, *artifacts, checksums]:
            destination = output / source.name
            if destination.is_dir():
                shutil.rmtree(destination)
            elif destination.exists():
                destination.unlink()
            shutil.move(str(source), destination)
    print(f"Built {output / (name + '.zip')}")
    if not args.notary_profile:
        print("Local preview only: not notarized for public distribution.")


if __name__ == "__main__":
    main()
