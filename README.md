# Red Eclipse Ultimate Mod Menu

A Windows EXE manager plus an installable in-game CubeScript menu for offline/local play.

## Implemented

- Detects the Steam Red Eclipse installation and reads its selected beta branch when Steam's app manifest is available.
- Identifies Red Eclipse 1.6 (classic), Red Eclipse 2.0 (public/stable), and labels the development branch separately.
- Installs the matching 1.6, 2.0, or 2.x development script pack into the user's Red Eclipse config directory.
- Backs up autoexec.cfg before changing it and adds a loader entry without replacing the user's existing config.
- Adds an in-game menu on F5 with real CubeScript actions:
  - Very easy, casual, normal and hard bot skill presets.
  - Bot population cap and balancing.
  - Movement speed presets.
  - Jump height presets.
  - Gravity presets.
  - Reset to the detected version's defaults and save settings.
- Removes the mod loader and scripts while preserving timestamped config backups.
- Checks GitHub Releases on startup and every six hours. Packaged builds automatically download and install a newer EXE, with a Windows toast and confirmation window.
- GitHub Actions builds a standalone Windows EXE and publishes it to Releases on every push to main.

## Important compatibility behavior

If the app cannot confidently identify the game version, it will not install a potentially incompatible pack. Use Locate Game to select the correct installation folder and check the Steam beta branch if detection still reports Unknown.

The 1.6 and 2.0 stable packs each retain their own compatibility file; the development-branch pack uses the newer engine defaults. Reset settings match the detected build. The settings are intended for offline/local games; online servers may restrict or override game variables.

## Download

Download RedEclipseUltimateModMenu.exe from the GitHub Releases page:
https://github.com/tuckerlowson-del/Red-Eclipse-UltimateModMenu/releases/latest

## Local build

~~~bash
python -m pip install pyinstaller winotify
pyinstaller --noconfirm --clean --onefile --windowed --name RedEclipseUltimateModMenu --add-data "modpacks;modpacks" app.py
~~~

Python is bundled into the EXE by PyInstaller; users do not need to install Python.

## Build verification

GitHub Actions runs Python syntax checks, verifies all three version-specific mod-pack files exist, builds the EXE, then publishes the EXE only if the build succeeds.
