from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

APP_NAME = "Red Eclipse Ultimate Mod Menu"
GITHUB_REPO = "tuckerlowson-del/Red-Eclipse-Ultimate-ModMenu"
ASSET_NAME = "RedEclipseUltimateModMenu.exe"
CHECK_INTERVAL_MS = 6 * 60 * 60 * 1000
LOADER_LINE = 'exec "red_eclipse_ultimate.cfg"'
LOADER_COMMENT = "// Red Eclipse Ultimate Mod Menu loader"
try:
    from version import APP_VERSION
except Exception:
    APP_VERSION = "0.2.0-dev"


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def windows_toast(title: str, message: str):
    try:
        from winotify import Notification, audio
        toast = Notification(app_id=APP_NAME, title=title, msg=message)
        toast.set_audio(audio.Default, loop=False)
        toast.show()
    except Exception:
        pass


def steam_roots() -> list[Path]:
    roots: list[Path] = []
    try:
        import winreg
        for hive, key in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
        ):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    value, _ = winreg.QueryValueEx(handle, "SteamPath")
                    roots.append(Path(value))
            except OSError:
                pass
    except Exception:
        pass

    for env in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
        value = os.environ.get(env)
        if value:
            roots.append(Path(value) / "Steam")

    expanded: list[Path] = []
    for root in roots:
        if root not in expanded:
            expanded.append(root)
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if vdf.exists():
            try:
                content = vdf.read_text(encoding="utf-8", errors="ignore")
                for value in re.findall(r'"path"\s*"([^"]+)"', content):
                    library = Path(value.replace("\\\\", "\\"))
                    if library not in expanded:
                        expanded.append(library)
            except OSError:
                pass
    return expanded


def locate_game() -> tuple[Path | None, Path | None, str]:
    candidates: list[Path] = []
    for root in steam_roots():
        candidates.extend([
            root / "steamapps" / "common" / "Red Eclipse",
            root / "steamapps" / "common" / "RedEclipse",
        ])
    for candidate in candidates:
        if not candidate.is_dir():
            continue
        # Search the complete game directory tree; Steam depots may nest the EXE.
        try:
            for current, dirs, files in os.walk(candidate):
                dirs[:] = [d for d in dirs if d.lower() not in
                           {"redist", "_commonredist", "windows", "system32"}]
                for filename in files:
                    if filename.lower() in {"redeclipse.exe", "red eclipse.exe"}:
                        exe = Path(current) / filename
                        return candidate, exe, detect_version(candidate, exe)
        except OSError:
            pass
    return None, None, "Not detected"


def detect_version(game_dir: Path, exe: Path) -> str:
    # Steam beta branch is the clearest indicator when the app manifest is available.
    for root in steam_roots():
        apps = root / "steamapps"
        if not apps.is_dir():
            continue
        try:
            for manifest in apps.glob("appmanifest_*.acf"):
                raw = manifest.read_text(encoding="utf-8", errors="ignore")
                if not re.search(r'"name"\s*"Red Eclipse"', raw, re.I):
                    continue
                beta = re.search(r'"BetaKey"\s*"([^"]*)"', raw, re.I)
                if beta:
                    branch = beta.group(1).strip().lower()
                    if branch == "classic":
                        return "1.6"
                    if branch in ("public", "stable", ""):
                        return "2.0"
                    if branch == "devel":
                        return "2.0-dev"
        except OSError:
            pass

    # Read Windows executable version metadata without requiring extra Python packages.
    try:
        escaped = str(exe).replace("'", "''")
        command = (
            f"(Get-Item -LiteralPath '{escaped}').VersionInfo.ProductVersion; "
            f"(Get-Item -LiteralPath '{escaped}').VersionInfo.FileVersion"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True, text=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        metadata = (result.stdout or "") + " " + (result.stderr or "")
        if re.search(r"(?<!\d)1\.6(?:\.0)?", metadata):
            return "1.6"
        if re.search(r"(?<!\d)2\.0(?:\.0)?", metadata):
            return "2.0"
    except Exception:
        pass

    # Conservative fallback: only identify an unambiguous version string in the executable.
    try:
        data = exe.read_bytes()
        found16 = b"1.6.0" in data or b"1.6.1" in data
        found20 = b"2.0.0" in data
        if found16 and not found20:
            return "1.6"
        if found20 and not found16:
            return "2.0"
    except OSError:
        pass
    return "Unknown — select the game folder again or check the Steam beta branch"


def user_game_home() -> Path:
    home = Path.home()
    options = [
        home / "Documents" / "My Games" / "Red Eclipse",
        home / "My Documents" / "My Games" / "Red Eclipse",
        Path(os.environ.get("USERPROFILE", str(home))) / "Documents" / "My Games" / "Red Eclipse",
    ]
    for path in options:
        if path.exists():
            return path
    return options[0]


class ModMenuApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("860x620")
        self.root.minsize(760, 560)
        self.root.configure(bg="#0b1018")
        self._update_lock = threading.Lock()
        self.game_dir: Path | None = None
        self.game_exe: Path | None = None
        self.game_version = "Not detected"
        self.game_home = user_game_home()
        self.status = tk.StringVar(value="Ready")
        self.detect_text = tk.StringVar(value="Scanning for Red Eclipse…")
        self.version_text = tk.StringVar(value="Version: —")
        self.install_text = tk.StringVar(value="Mod status: Not installed")
        self._build()
        self.refresh_detection()
        self.root.after(1800, self.check_updates)
        self.root.after(CHECK_INTERVAL_MS, self._scheduled_check)

    def _build(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#0b1018")
        style.configure("Panel.TFrame", background="#121c29")
        style.configure("TLabel", background="#0b1018", foreground="#dce7f5", font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background="#121c29", foreground="#9aadc2", font=("Segoe UI", 9))
        style.configure("Title.TLabel", background="#0b1018", foreground="#f2f6fc", font=("Segoe UI", 23, "bold"))
        style.configure("Accent.TLabel", background="#0b1018", foreground="#63e6ad", font=("Segoe UI", 10, "bold"))
        style.configure("PanelTitle.TLabel", background="#121c29", foreground="#f2f6fc", font=("Segoe UI", 12, "bold"))
        style.configure("TButton", font=("Segoe UI", 9, "bold"), padding=(12, 9), background="#203248", foreground="#edf5ff")
        style.map("TButton", background=[("active", "#2c4663")], foreground=[("disabled", "#718096")])
        style.configure("Accent.TButton", background="#087b58", foreground="white")
        style.map("Accent.TButton", background=[("active", "#0a986b")])
        style.configure("Danger.TButton", background="#63313a", foreground="white")
        style.map("Danger.TButton", background=[("active", "#81404b")])

        outer = ttk.Frame(self.root, padding=24)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x")
        ttk.Label(header, text="RED ECLIPSE", style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text="ULTIMATE MOD MENU  •  OFFLINE MOD MANAGER", style="Accent.TLabel").pack(anchor="w", pady=(3, 18))

        status_panel = ttk.Frame(outer, style="Panel.TFrame", padding=18)
        status_panel.pack(fill="x", pady=(0, 14))
        ttk.Label(status_panel, text="GAME DETECTION", style="PanelTitle.TLabel").pack(anchor="w")
        ttk.Label(status_panel, textvariable=self.detect_text, style="Muted.TLabel").pack(anchor="w", pady=(8, 3))
        ttk.Label(status_panel, textvariable=self.version_text, style="Muted.TLabel").pack(anchor="w", pady=2)
        ttk.Label(status_panel, textvariable=self.install_text, style="Muted.TLabel").pack(anchor="w", pady=2)
        buttons = ttk.Frame(status_panel, style="Panel.TFrame")
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="RESCAN", command=self.refresh_detection).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="LOCATE GAME", command=self.choose_game_folder).pack(side="left", padx=8)
        ttk.Button(buttons, text="OPEN GAME FOLDER", command=self.open_game_folder).pack(side="left", padx=8)
        version_buttons = ttk.Frame(status_panel, style="Panel.TFrame")
        version_buttons.pack(fill="x", pady=(8, 0))
        ttk.Label(version_buttons, text="MANUAL VERSION:", style="Muted.TLabel").pack(side="left", padx=(0, 8))
        ttk.Button(version_buttons, text="SET VERSION: 1.6 CLASSIC", command=self.set_version_16).pack(side="left", padx=6)
        ttk.Button(version_buttons, text="SET VERSION: 2.0 PUBLIC", command=self.set_version_20).pack(side="left", padx=6)

        mid = ttk.Frame(outer)
        mid.pack(fill="both", expand=True)
        left = ttk.Frame(mid, style="Panel.TFrame", padding=18)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        right = ttk.Frame(mid, style="Panel.TFrame", padding=18)
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))

        ttk.Label(left, text="MOD INSTALLATION", style="PanelTitle.TLabel").pack(anchor="w")
        ttk.Label(left, text="Installs the version-matched CubeScript pack into your personal Red Eclipse config folder. Existing autoexec.cfg is backed up first.", style="Muted.TLabel", wraplength=330, justify="left").pack(anchor="w", pady=(8, 16))
        ttk.Button(left, text="INSTALL / REPAIR MOD", style="Accent.TButton", command=self.install_mod).pack(fill="x", pady=4)
        ttk.Button(left, text="REMOVE MOD", style="Danger.TButton", command=self.remove_mod).pack(fill="x", pady=4)
        ttk.Button(left, text="OPEN MOD CONFIG FOLDER", command=self.open_config_folder).pack(fill="x", pady=4)
        ttk.Label(left, text="In game: press F5 to open the menu. Use Escape to close it.", style="Muted.TLabel", wraplength=330).pack(anchor="w", pady=(16, 0))

        ttk.Label(right, text="IN-GAME FEATURES", style="PanelTitle.TLabel").pack(anchor="w")
        features = [
            "Bot difficulty presets — very easy, casual, normal, hard",
            "Bot population cap and balancing controls",
            "Movement speed presets",
            "Jump height presets",
            "Gravity presets",
            "Reset defaults and save settings",
            "Separate 1.6, 2.0 stable and development script packs",
        ]
        for item in features:
            ttk.Label(right, text="•  " + item, style="Muted.TLabel", wraplength=330, justify="left").pack(anchor="w", pady=5)
        ttk.Label(right, text="The menu changes real game variables. Weapon-related modifications and engine-level features are not included.", style="Muted.TLabel", wraplength=330).pack(anchor="w", pady=(12, 0))

        footer = ttk.Frame(outer)
        footer.pack(fill="x", pady=(16, 0))
        ttk.Label(footer, textvariable=self.status, style="Accent.TLabel").pack(side="left")
        ttk.Button(footer, text="CHECK FOR UPDATES", command=self.check_updates).pack(side="right")
        ttk.Label(outer, text=f"Build {APP_VERSION}  •  GitHub Releases auto-build enabled", foreground="#63768c").pack(anchor="w", pady=(10, 0))

    def refresh_detection(self):
        self.game_dir, self.game_exe, self.game_version = locate_game()
        if self.game_dir and self.game_exe:
            self.detect_text.set(f"Found: {self.game_dir}")
            self.version_text.set(f"Detected game version: {self.game_version}")
        else:
            self.detect_text.set("Red Eclipse was not found in the usual Steam library folders.")
            self.version_text.set("Use LOCATE GAME to select its installation folder.")
        self._refresh_install_state()
        self.status.set("Game scan complete")

    def choose_game_folder(self):
        folder = filedialog.askdirectory(title="Select the Red Eclipse installation folder")
        if not folder:
            return
        path = Path(folder)
        exe = None
        try:
            for current, dirs, files in os.walk(path):
                dirs[:] = [d for d in dirs if d.lower() not in
                           {"redist", "_commonredist", "windows", "system32"}]
                match = next((name for name in files
                              if name.lower() in {"redeclipse.exe", "red eclipse.exe"}), None)
                if match:
                    exe = Path(current) / match
                    break
        except OSError:
            pass
        if exe is None:
            selected = filedialog.askopenfilename(
                title="Select the Red Eclipse game executable",
                filetypes=[("Red Eclipse executable", "*.exe"), ("All files", "*.*")]
            )
            if selected:
                exe = Path(selected)
                path = exe.parent
        if exe is None:
            messagebox.showerror("Red Eclipse not found", "No Red Eclipse executable was found in that folder or its subfolders.")
            return
        self.game_dir, self.game_exe = path, exe
        self.game_version = detect_version(path, exe)
        self.detect_text.set(f"Selected: {path}")
        self.version_text.set(f"Detected game version: {self.game_version}")
        self._refresh_install_state()

    def set_version_16(self):
        if not self.game_exe or not self.game_exe.is_file():
            messagebox.showwarning("Select the game first", "Use LOCATE GAME and select your Red Eclipse 1.6 installation first.")
            return
        self.game_version = "1.6"
        self.version_text.set("Game version: 1.6 classic (manually selected)")
        self._refresh_install_state()
        self.status.set("Red Eclipse 1.6 classic selected")

    def set_version_20(self):
        if not self.game_exe or not self.game_exe.is_file():
            messagebox.showwarning("Select the game first", "Use LOCATE GAME and select your Red Eclipse installation first.")
            return
        self.game_version = "2.0"
        self.version_text.set("Game version: 2.0 stable (Steam Default Public — user confirmed)")
        self._refresh_install_state()
        self.status.set("Red Eclipse 2.0 stable selected")

    def _refresh_install_state(self):
        autoexec = self.game_home / "autoexec.cfg"
        script_exists = (self.game_home / "red_eclipse_ultimate.cfg").is_file()
        loaded = autoexec.exists() and LOADER_LINE in autoexec.read_text(encoding="utf-8", errors="ignore")
        self.install_text.set("Mod status: Installed" if script_exists and loaded else "Mod status: Not installed")

    def _selected_pack(self) -> Path | None:
        if self.game_version == "1.6":
            return resource_path("modpacks/red_eclipse_ultimate_1_6.cfg")
        if self.game_version == "2.0":
            return resource_path("modpacks/red_eclipse_ultimate_2_0.cfg")
        if self.game_version == "2.0-dev":
            return resource_path("modpacks/red_eclipse_ultimate_devel.cfg")
        return None

    def install_mod(self):
        if not self.game_dir or not self.game_exe:
            messagebox.showwarning("Game not found", "Locate your Red Eclipse installation first.")
            return
        pack = self._selected_pack()
        if pack is None or not pack.is_file():
            messagebox.showwarning(
                "Game version not selected",
                "The game version is unknown or its matching mod pack is missing.\n\n"
                "Use SET VERSION: 1.6 CLASSIC for Red Eclipse 1.6, or "
                "SET VERSION: 2.0 PUBLIC for Red Eclipse 2.0. "
                "Only select the version that is actually installed."
            )
            return
        try:
            self.game_home.mkdir(parents=True, exist_ok=True)
            autoexec = self.game_home / "autoexec.cfg"
            if autoexec.exists():
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                backup = autoexec.with_name(f"autoexec.cfg.reum-backup-{stamp}")
                shutil.copy2(autoexec, backup)
            shutil.copy2(pack, self.game_home / "red_eclipse_ultimate.cfg")
            existing = autoexec.read_text(encoding="utf-8", errors="ignore") if autoexec.exists() else ""
            if LOADER_LINE not in existing:
                addition = ("\n" if existing and not existing.endswith("\n") else "")
                addition += f"\n{LOADER_COMMENT}\n{LOADER_LINE}\n"
                autoexec.write_text(existing + addition, encoding="utf-8")
            self._refresh_install_state()
            self.status.set(f"Installed Red Eclipse {self.game_version} mod pack")
            messagebox.showinfo("Installation complete", "The matching mod pack is installed. Start Red Eclipse and press F5 to open the menu.")
        except Exception as exc:
            messagebox.showerror("Installation failed", str(exc))
            self.status.set("Installation failed")

    def remove_mod(self):
        try:
            autoexec = self.game_home / "autoexec.cfg"
            if autoexec.exists():
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                shutil.copy2(autoexec, autoexec.with_name(f"autoexec.cfg.reum-backup-{stamp}"))
                lines = autoexec.read_text(encoding="utf-8", errors="ignore").splitlines()
                kept = [line for line in lines if line.strip() not in (LOADER_LINE, LOADER_COMMENT)]
                if kept:
                    autoexec.write_text("\n".join(kept).rstrip() + "\n", encoding="utf-8")
                else:
                    autoexec.unlink()
            for name in ("red_eclipse_ultimate.cfg", "red_eclipse_ultimate_1_6.cfg", "red_eclipse_ultimate_2_0.cfg"):
                (self.game_home / name).unlink(missing_ok=True)
            self._refresh_install_state()
            self.status.set("Mod removed; backups preserved")
            messagebox.showinfo("Mod removed", "The REUM loader and mod scripts were removed. Your autoexec backups were kept.")
        except Exception as exc:
            messagebox.showerror("Removal failed", str(exc))

    def open_game_folder(self):
        if self.game_dir and self.game_dir.exists():
            os.startfile(self.game_dir)
        else:
            messagebox.showinfo("Game folder", "Red Eclipse has not been detected yet.")

    def open_config_folder(self):
        self.game_home.mkdir(parents=True, exist_ok=True)
        os.startfile(self.game_home)

    def _scheduled_check(self):
        self.check_updates()
        self.root.after(CHECK_INTERVAL_MS, self._scheduled_check)

    def check_updates(self):
        if not self._update_lock.acquire(blocking=False):
            return
        self.status.set("Checking GitHub Releases…")
        threading.Thread(target=self._check_updates_worker, daemon=True).start()

    def _check_updates_worker(self):
        try:
            url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
            req = urllib.request.Request(url, headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "RedEclipseUltimateModMenu"})
            with urllib.request.urlopen(req, timeout=25) as response:
                release = json.loads(response.read().decode("utf-8"))
            latest = str(release.get("tag_name", "")).removeprefix("v")
            asset = next((a for a in release.get("assets", []) if a.get("name") == ASSET_NAME), None)
            if not latest or not asset:
                self._set_status("Latest release has no EXE asset.")
                return
            if latest == APP_VERSION:
                self._set_status(f"Up to date • {APP_VERSION}")
                return
            if not getattr(sys, "frozen", False):
                self._set_status(f"Update {latest} is available (run the packaged EXE to auto-update).")
                return
            self._set_status(f"Update {latest} found — downloading…")
            downloaded = self._download_update(asset["browser_download_url"], asset.get("digest"))
            self.root.after(0, lambda: self._finish_update(latest, downloaded))
        except urllib.error.HTTPError as exc:
            self._set_status(f"Update check failed (HTTP {exc.code}).")
        except Exception as exc:
            error_text = str(exc)
            self._set_status(f"Update failed: {error_text}")
            self.root.after(0, lambda msg=error_text: messagebox.showerror("Red Eclipse update failed", msg))
        finally:
            self._update_lock.release()

    def _download_update(self, url: str, expected_digest: str | None) -> Path:
        temp_dir = Path(tempfile.mkdtemp(prefix="red-eclipse-update-"))
        new_exe = temp_dir / ASSET_NAME
        req = urllib.request.Request(url, headers={"User-Agent": "RedEclipseUltimateModMenu"})
        digest = hashlib.sha256()
        with urllib.request.urlopen(req, timeout=180) as response, new_exe.open("wb") as out:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
        if expected_digest and expected_digest.startswith("sha256:"):
            if digest.hexdigest().lower() != expected_digest.split(":", 1)[1].lower():
                new_exe.unlink(missing_ok=True)
                raise RuntimeError("Downloaded update failed its SHA-256 integrity check.")
        if new_exe.stat().st_size < 100_000:
            new_exe.unlink(missing_ok=True)
            raise RuntimeError("Downloaded EXE is unexpectedly small; refusing to install it.")
        return new_exe

    def _finish_update(self, version: str, downloaded: Path):
        message = f"Version {version} is downloaded. The app will now restart to install it."
        windows_toast("Red Eclipse update downloaded", message)
        messagebox.showinfo("Update downloaded", message)
        try:
            current_exe = Path(sys.executable).resolve()
            if current_exe.name.lower() != ASSET_NAME.lower():
                raise RuntimeError(f"Install the app as {ASSET_NAME} to enable automatic replacement.")
            updater = downloaded.parent / "install-update.cmd"
            updater.write_text(
                "@echo off\r\n"
                "timeout /t 2 /nobreak >nul\r\n"
                f'copy /Y "{downloaded}" "{current_exe}" >nul\r\n'
                f'if errorlevel 1 (start "" "{downloaded}" & exit /b 1)\r\n'
                f'start "" "{current_exe}"\r\n'
                'del "%~f0"\r\n',
                encoding="utf-8")
            subprocess.Popen(["cmd.exe", "/c", str(updater)],
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.root.destroy()
        except Exception as exc:
            messagebox.showerror("Update install failed", str(exc))

    def _set_status(self, value: str):
        self.root.after(0, lambda: self.status.set(value))


if __name__ == "__main__":
    window = tk.Tk()
    ModMenuApp(window)
    window.mainloop()
