from __future__ import annotations
import json, subprocess, sys, tempfile, threading, urllib.request, urllib.error
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

APP_NAME = "Red Eclipse Ultimate Mod Menu"
GITHUB_REPO = "tuckerlowson-del/Red-Eclipse-Ultimate-ModMenu"
ASSET_NAME = "RedEclipseUltimateModMenu.exe"
try:
    from version import APP_VERSION
except Exception:
    APP_VERSION = "0.1.0-dev"

class ModMenuApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("560x360")
        self.root.minsize(500, 320)
        self.root.configure(bg="#10151f")
        self.status = tk.StringVar(value=f"Version {APP_VERSION} • Ready")
        tk.Label(root, text="RED ECLIPSE", bg="#10151f", fg="#e8edf5", font=("Segoe UI", 22, "bold")).pack(pady=(24, 2))
        tk.Label(root, text="ULTIMATE MOD MENU", bg="#10151f", fg="#65e6a5", font=("Segoe UI", 12, "bold")).pack(pady=(0, 18))
        tk.Label(root, text="Mod manager foundation", bg="#10151f", fg="#c2ccda", font=("Segoe UI", 11)).pack(pady=4)
        tk.Label(root, text="The in-game CubeScript menu and gameplay options are being developed.\nThis app currently provides release update checking.", bg="#10151f", fg="#9eacbf", justify="center", font=("Segoe UI", 9)).pack(pady=12)
        tk.Button(root, text="CHECK FOR UPDATES", command=self.check_updates, bg="#176b4a", fg="white", activebackground="#21865f", activeforeground="white", relief="flat", padx=20, pady=10, font=("Segoe UI", 10, "bold")).pack(pady=12)
        tk.Label(root, textvariable=self.status, bg="#10151f", fg="#65e6a5", font=("Segoe UI", 9)).pack(side="bottom", pady=18)

    def check_updates(self):
        self.status.set("Checking GitHub Releases…")
        threading.Thread(target=self._check_updates_worker, daemon=True).start()

    def _check_updates_worker(self):
        try:
            url = "https://api.github.com/repos/" + GITHUB_REPO + "/releases/latest"
            req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "RedEclipseUltimateModMenu"})
            with urllib.request.urlopen(req, timeout=20) as response:
                release = json.loads(response.read().decode("utf-8"))
            latest = str(release.get("tag_name", "")).lstrip("v")
            current = APP_VERSION.split("+")[0]
            asset = next((a for a in release.get("assets", []) if a.get("name") == ASSET_NAME), None)
            if not latest or not asset:
                self._set_status("No published EXE asset found.")
                return
            if latest == current:
                self._set_status("You are up to date • " + APP_VERSION)
                return
            if not self._ask_update(latest):
                self._set_status("Update available: " + latest)
                return
            self._set_status("Downloading update " + latest + "…")
            self._download_and_replace(asset["browser_download_url"])
        except urllib.error.HTTPError as exc:
            self._set_status("Update check failed (HTTP " + str(exc.code) + ").")
        except Exception as exc:
            self._set_status("Update check failed: " + str(exc))

    def _ask_update(self, version):
        result, event = {"yes": False}, threading.Event()
        def ask():
            result["yes"] = messagebox.askyesno("Update available", "Version " + version + " is available. Download and install it now?")
            event.set()
        self.root.after(0, ask)
        event.wait()
        return result["yes"]

    def _download_and_replace(self, url):
        if not getattr(sys, "frozen", False):
            self._set_status("Auto-replacement is available in packaged EXE builds.")
            return
        current_exe = Path(sys.executable).resolve()
        if current_exe.name != ASSET_NAME:
            self._set_status("Cannot safely replace this executable name.")
            return
        temp_dir = Path(tempfile.mkdtemp(prefix="re-update-"))
        new_exe = temp_dir / ASSET_NAME
        req = urllib.request.Request(url, headers={"User-Agent": "RedEclipseUltimateModMenu"})
        with urllib.request.urlopen(req, timeout=120) as response, new_exe.open("wb") as out:
            out.write(response.read())
        updater = temp_dir / "update.cmd"
        updater.write_text("@echo off\r\ntimeout /t 2 /nobreak >nul\r\ncopy /Y \"" + str(new_exe) + "\" \"" + str(current_exe) + "\" >nul\r\nstart \"\" \"" + str(current_exe) + "\"\r\ndel \"%~f0\"\r\n", encoding="utf-8")
        subprocess.Popen(["cmd.exe", "/c", str(updater)], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.root.after(0, self.root.destroy)

    def _set_status(self, text):
        self.root.after(0, lambda: self.status.set(text))

if __name__ == "__main__":
    window = tk.Tk()
    ModMenuApp(window)
    window.mainloop()
