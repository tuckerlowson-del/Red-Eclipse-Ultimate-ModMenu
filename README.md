# Red Eclipse Ultimate Mod Menu

Windows companion app and future offline mod package for Red Eclipse.

## Current status
- GitHub Actions builds a standalone Windows EXE on every push to `main`.
- A successful build publishes the EXE to GitHub Releases.
- Packaged builds can check the latest GitHub Release and replace themselves after user confirmation.
- The in-game CubeScript menu and gameplay modifications are not implemented yet; proposed features must be verified against the actual game version before being advertised as working.

## Download
Get the newest `RedEclipseUltimateModMenu.exe` from the [Releases page](https://github.com/tuckerlowson-del/Red-Eclipse-Ultimate-ModMenu/releases/latest).

## Local build
```bash
python -m pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name RedEclipseUltimateModMenu app.py
```

## Automated releases
Every push to `main` triggers a Windows build. Only successful builds create a versioned GitHub Release and upload the EXE.

## Auto-updates
The packaged app checks the GitHub latest-release API when the user presses CHECK FOR UPDATES. It asks before downloading the EXE and replacing the running app.

## Compatibility
The planned game mod targets offline/local bot matches. Back up game configuration before installing future mod files.
