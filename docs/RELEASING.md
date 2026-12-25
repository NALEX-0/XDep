# macOS release preparation

The release branch builds a standalone XDep app containing Python, PySide6 and its Python dependencies. Git is still an external requirement. No credentials, saved repository lists or trusted-host files belong in a release artifact.

## Current preview

- Version: 0.1.0; macOS 14 or later.
- The preview built on this Mac is Apple Silicon (`arm64`).
- Outputs: `dist/XDep.app`, a ZIP, an optional drag-and-drop DMG, a JSON manifest and SHA256 checksums.
- Filenames ending in `-unsigned` are ad-hoc-signed local previews, not Developer ID signed/notarized public releases.
- A bundled offline self-test and the source tests have been run. A separate clean Mac, Intel build, real-server transfer and Apple notarization still require release validation.

## Build locally

From the project directory on macOS, with Apple's Command Line Tools installed:

```sh
python3 -m venv .venv-build
.venv-build/bin/python -m pip install -c requirements-build.lock -e '.[test,build]'
.venv-build/bin/python -m pytest -q
.venv-build/bin/python scripts/build_macos.py --dmg
```

Use `--replace` to replace previous generated artifacts, or `--output-dir /another/directory`. Builds stage artifacts in a temporary directory, so a failed build does not replace the previous output. Build and distribution directories are ignored by Git.

To test the actual bundle without a server or personal settings:

```sh
QT_QPA_PLATFORM=offscreen dist/XDep.app/Contents/MacOS/XDep --self-test --report /tmp/xdep-self-test.json
cat /tmp/xdep-self-test.json
```

The diagnostic uses temporary directories and synthetic data; it checks Qt, bundled crypto, Git scanning and local backup/overwrite behavior. It never uses the real `.env` or opens a network connection. Also launch the app normally and test the menu, repository form and first-run configuration.

## Settings and clean installs

Development runs keep `.env` and `repositories.json` in the project root. Packaged apps store `.env`, `repositories.json` and approved public host keys outside the app, normally at:

```text
~/Library/Application Support/XDep/XDep/
```

On first launch the app creates a commented, empty connection template there. Use **Settings → Edit connections…**, save your configuration, then **Refresh connections**. **Settings → Open settings folder** opens the containing folder. There is still one `.env`, automatically reloaded on each startup; no file chooser is needed. Packaged apps do not import personal files from the build directory or from beside a downloaded app.

Existing settings are never overwritten by template initialization or app updates. To bring development settings into a released copy, explicitly copy your `.env` and repository list into the settings folder yourself. Do not copy these personal files into the app bundle, disk image, or ZIP.

## Apple signing and notarization

Install your **Developer ID Application** certificate in Keychain first. The builder passes that identity to PyInstaller, which signs the app and collected binaries and enables hardened runtime. See the [PyInstaller macOS signing notes](https://www.pyinstaller.org/en/stable/feature-notes.html#macos-binary-code-signing).

Store notarization credentials in Keychain, not in XDep's server `.env`. For example, run `xcrun notarytool store-credentials XDep-notary` and follow its credential prompts. The actual certificate name and team are yours to supply.

```sh
.venv-build/bin/python scripts/build_macos.py --dmg --replace \
  --sign-identity 'Developer ID Application: Your Name (TEAMID)' \
  --notary-profile XDep-notary
```

Passing `--notary-profile` explicitly submits the generated build to Apple's notarization service. The script waits for acceptance, staples the app, recreates the ZIP, and separately signs/notarizes/staples the DMG. It stops on rejected submissions. Signing without a notary profile produces `-unnotarized` filenames. See [Apple's notarization workflow](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow/).

Verify the final signed artifacts before upload:

```sh
codesign --verify --deep --strict --verbose=2 dist/XDep.app
xcrun stapler validate dist/XDep.app
spctl --assess --type execute --verbose dist/XDep.app
```

The build script never uploads a release to a website or Git host. Apple submission happens only when explicitly requested with a notarization profile.

## Architectures

The default target matches the Python process architecture. `--target-arch arm64`, `--target-arch x86_64` and `--target-arch universal2` are supported by the builder, but the Python installation and every compiled dependency must support that target. PyInstaller rejects incompatible slices. Do not label an arm64 build as universal. Use an Intel environment for an Intel build, or a verified universal2 Python and dependencies for a universal build. Test every architecture you publish.

## Before public distribution

- Choose the intended XDep license and review distribution requirements for bundled Python, Qt/PySide and other dependencies. Generated third-party license notices are included in `xdep/resources/THIRD_PARTY_NOTICES.txt` inside the bundle; review them rather than assuming generation completes every obligation.
- Review the current bundle identifier (`com.xdep.desktop`), version (`pyproject.toml` and `xdep.__version__`), branding/icon, and minimum supported macOS.
- Use a Developer ID signed and notarized build, not the current unsigned preview. Keep certificate/private-key material out of Git.
- Test a clean standard-user account: install from DMG to Applications, start without development Python, edit connections, save repositories, restart, and upgrade without losing settings.
- Verify the app handles a missing Git installation clearly, then install Git and exercise repository scanning. Finder launches have a smaller PATH than Terminal.
- With a server you explicitly approve, validate password authentication, host-key review and mismatch rejection, preview, upload, optional local backups, cancellation, permissions errors and servers without atomic POSIX rename.
- Inspect the artifact manifest, verify checksums, and rerun the personal-file audit. Only public code/resources should be present. The spec uses an explicit resource list; it never includes the project directory wholesale.
- Publish the final ZIP/DMG plus its checksums and installation requirements to the download location you choose. This preparation does not publish anything.
