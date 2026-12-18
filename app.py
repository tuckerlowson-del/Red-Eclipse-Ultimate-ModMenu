from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import urllib.request
import urllib.error
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

APP_NAME = "Red Eclipse Ultimate Mod Menu"
GITHUB_REPO = "tuckerlowson-del/Red-Eclipse-Ultimate-ModMenu"
ASSET_NAME = "RedEclipseUltimateModMenu.exe"
CHECK_INTERVAL_MS = 6 * 60 * 60 * 1000  # check every six hours
try:
    from version import APP_VERSION
except Exception:
    APP_VERSION = "0.1.0-dev"


def windows_toast(title: str, message: str):
    """Show a native Windows toast when the optional winotify package is installed."""
    try:
        from winotify import Notification, audio
        toast = Notification(app_id=APP_NAME, title=title, msg=message)
        toast.set_audio(audio.Default, loop=False)
        toast.show()
    except Exception:
        # In-app notification remains available if Windows toast support is unavailable.
        pass


class ModMenuApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("560x360")
        self.root.minsize(500, 320)
        self.root.configure(bg="#10151f")
        self.status = tk.StringVar(value=f"Version {APP_VERSION} • Starting")
        self._update_lock = threading.Lock()
        self._build()
        self.root.after(1800, self.check_updates)  # automatic check on startup
        self.root.after(CHECK_INTERVAL_MS, self._scheduled_check)

    def _build(self):
        tk.Label(self.root, text="RED ECLIPSE", bg="#10151f", fg="#e8edf5",
                 font=("Segoe UI", 22, "bold")).pack(pady=(24, 2))
        tk.Label(self.root, text="ULTIMATE MOD MENU", bg="#10151f", fg="#65e6a5",
                 font=("Segoe UI", 12, "bold")).pack(pady=(0, 18))
        tk.Label(self.root, text="Mod manager foundation", bg="#10151f", fg="#c2ccda",
                 font=("Segoe UI", 11)).pack(pady=4)
        tk.Label(self.root,
                 text="The in-game CubeScript menu and gameplay options are being developed.\\n"
                      "Automatic release checking and updating are enabled.",
                 bg="#10151f", fg="#9eacbf", justify="center",
                 font=("Segoe UI", 9)).pack(pady=12)
        tk.Button(self.root, text="CHECK FOR UPDATES", command=self.check_updates,
                  bg="#176b4a", fg="white", activebackground="#21865f",
                  activeforeground="white", relief="flat", padx=20, pady=10,
                  font=("Segoe UI", 10, "bold")).pack(pady=12)
        tk.Label(self.root, textvariable=self.status, bg="#10151f", fg="#65e6a5",
                 font=("Segoe UI", 9), wraplength=500).pack(side="bottom", pady=18)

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
            current = APP_VERSION
            asset = next((a for a in release.get("assets", [])
                          if a.get("name") == ASSET_NAME), None)
            if not latest or not asset:
                self._set_status("No installer asset is attached to the latest release.")
                return
            if latest == current:
                self._set_status(f"You're up to date • {APP_VERSION}")
                return
            if not getattr(sys, "frozen", False):
                self._set_status(f"Update {latest} is available (auto-install works in the EXE).")
                return

            self._set_status(f"New version {latest} found. Downloading automatically…")
            downloaded = self._download_update(asset["browser_download_url"], asset.get("digest"))
            self._set_status(f"Update {latest} downloaded. Installing and restarting…")
            self.root.after(0, lambda: self._notify_update(latest))
            self._launch_replacer(downloaded)
        except urllib.error.HTTPError as exc:
            self._set_status(f"Update check failed (HTTP {exc.code}).")
        except Exception as exc:
            self._set_status(f"Update failed: {exc}")
            self.root.after(0, lambda: messagebox.showerror(
                "Red Eclipse update failed", str(exc)))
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

    def _notify_update(self, version: str):
        message = f"Version {version} downloaded. The app is restarting to finish the update."
        windows_toast("Red Eclipse update downloaded", message)
        messagebox.showinfo("Update downloaded", message)

    def _launch_replacer(self, new_exe: Path):
        current_exe = Path(sys.executable).resolve()
        if current_exe.name.lower() != ASSET_NAME.lower():
            raise RuntimeError(f"Install the app as {ASSET_NAME} to enable automatic replacement.")
        updater = new_exe.parent / "install-update.cmd"
        updater.write_text(
            "@echo off\\r\\n"
            "timeout /t 3 /nobreak >nul\\r\\n"
            f'copy /Y "{new_exe}" "{current_exe}" >nul\\r\\n'
            f'if errorlevel 1 (start "" "{new_exe}" & exit /b 1)\\r\\n'
            f'start "" "{current_exe}"\\r\\n'
            'del "%~f0"\\r\\n',
            encoding="utf-8")
        subprocess.Popen(["cmd.exe", "/c", str(updater)],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.root.after(0, self.root.destroy)

    def _set_status(self, text: str):
        self.root.after(0, lambda: self.status.set(text))


if __name__ == "__main__":
    window = tk.Tk()
    ModMenuApp(window)
    window.mainloop()
