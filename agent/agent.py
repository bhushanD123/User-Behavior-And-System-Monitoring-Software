"""
Desktop Agent — upgraded desktop_monitor.py
============================================
Now sends all data to the Monitor Backend API in real time.
Screenshots are uploaded to the server.

Setup:
  1. pip install psutil pillow pystray requests
  2. Set SERVER_URL below (or env var MONITOR_SERVER)
  3. Set your username/password (or env vars MONITOR_USER / MONITOR_PASS)

Run:
  python agent.py
"""

import time, datetime, collections, platform, sys, os, threading
import requests

OS = platform.system()
SERVER_URL = os.getenv("MONITOR_SERVER", "http://localhost:5000")
USERNAME   = os.getenv("MONITOR_USER",   "admin")
PASSWORD   = os.getenv("MONITOR_PASS",   "admin123")

try:
    from PIL import ImageGrab, Image, ImageDraw   # type: ignore[import]
    SCREENSHOT_AVAILABLE = True
except ImportError:
    SCREENSHOT_AVAILABLE = False

try:
    import pystray                                # type: ignore[import]
    from PIL import Image as PilImage             # type: ignore[import]
    TRAY_AVAILABLE = True
except ImportError:
    TRAY_AVAILABLE = False

try:
    import psutil                                 # type: ignore[import]
except ImportError:
    psutil = None

# ── App categories ────────────────────────────────────────────────────────────
APP_CATEGORIES = {
    "Code.exe":"Work","Cursor.exe":"Work","devenv.exe":"Work",
    "pycharm64.exe":"Work","notepad++.exe":"Work","notepad.exe":"Work",
    "WINWORD.EXE":"Work","EXCEL.EXE":"Work","POWERPNT.EXE":"Work",
    "WindowsTerminal.exe":"Work","cmd.exe":"Work","powershell.exe":"Work",
    "chrome.exe":"Browser","opera.exe":"Browser","firefox.exe":"Browser",
    "msedge.exe":"Browser","brave.exe":"Browser",
    "vlc.exe":"Entertainment","Spotify.exe":"Entertainment",
    "Discord.exe":"Entertainment","steam.exe":"Entertainment",
    "explorer.exe":"System","SearchHost.exe":"System",
    "Taskmgr.exe":"System","geek64.exe":"System",
    "OfficeClickToRun.exe":"System",
}
def get_category(app): return APP_CATEGORIES.get(app, "Other")

# ── Active window ─────────────────────────────────────────────────────────────
def get_active_window():
    try:
        if OS == "Windows":
            import ctypes
            hwnd = ctypes.windll.user32.GetForegroundWindow()           # type: ignore
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)    # type: ignore
            buf = ctypes.create_unicode_buffer(length + 1)
            ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)  # type: ignore
            title = buf.value or "Unknown"
            pid = ctypes.c_ulong()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))  # type: ignore
            try:
                app = psutil.Process(pid.value).name() if psutil else "Unknown"
            except Exception:
                app = "Unknown"
            return app, title
        elif OS == "Darwin":
            try:
                from AppKit import NSWorkspace  # type: ignore
                active = NSWorkspace.sharedWorkspace().activeApplication()
                app = active.get("NSApplicationName","Unknown")
            except ImportError:
                app = "Unknown"
            return app, app
        elif OS == "Linux":
            try:
                from Xlib import display as xdisplay, X  # type: ignore
                d = xdisplay.Display()
                root = d.screen().root
                active_id = root.get_full_property(d.intern_atom("_NET_ACTIVE_WINDOW"), X.AnyPropertyType)
                if not active_id or not active_id.value:
                    return "Unknown","Unknown"
                win = d.create_resource_object("window", active_id.value[0])
                name = win.get_full_property(d.intern_atom("_NET_WM_NAME"), 0)
                title = name.value.decode("utf-8","replace") if name else "Unknown"
                cls = win.get_full_property(d.intern_atom("WM_CLASS"), X.AnyPropertyType)
                parts = cls.value.split(b"\x00") if cls else []
                app = parts[1].decode("utf-8","replace") if len(parts)>1 else "Unknown"
                return app, title
            except ImportError:
                return "Unknown","Unknown"
    except Exception as e:
        return "Error", str(e)
    return "Unknown","Unknown"

# ── Screenshot ────────────────────────────────────────────────────────────────
def take_screenshot(token, app, ts):
    if not SCREENSHOT_AVAILABLE:
        return ""
    try:
        img = ImageGrab.grab()
        img.thumbnail((480, 270))
        from io import BytesIO
        buf = BytesIO()
        img.save(buf, "JPEG", quality=60)
        buf.seek(0)
        safe_app = app.replace(".exe","").replace(" ","_")
        ts_str   = datetime.datetime.fromtimestamp(ts).strftime("%H%M%S")
        fname    = f"{ts_str}_{safe_app}.jpg"
        r = requests.post(
            f"{SERVER_URL}/api/agent/screenshot",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": (fname, buf, "image/jpeg")},
            timeout=10,
        )
        if r.status_code == 200:
            return r.json().get("filename", "")
    except Exception:
        pass
    return ""

# ── Tray icon ─────────────────────────────────────────────────────────────────
def make_tray_icon():
    try:
        img  = PilImage.new("RGBA", (64,64), (0,0,0,0))
        draw = ImageDraw.Draw(img)
        draw.ellipse([8,8,56,56], fill=(74,240,196,255))
        draw.ellipse([20,20,44,44], fill=(13,15,20,255))
        return img
    except Exception:
        return PilImage.new("RGBA", (64,64), (74,240,196,255))

# ── Agent class ───────────────────────────────────────────────────────────────
class DesktopAgent:
    def __init__(self):
        self.token      = None
        self.session_id = None
        self._current   = None
        self._since     = 0.0
        self._running   = False
        self._tray      = None

    # ── Auth ──────────────────────────────────────────────────────────────────
    def login(self):
        try:
            r = requests.post(f"{SERVER_URL}/api/auth/login",
                              json={"username": USERNAME, "password": PASSWORD},
                              timeout=10)
            if r.status_code == 200:
                self.token = r.json()["token"]
                print(f"  Logged in as {USERNAME}")
                return True
            else:
                print(f"  Login failed: {r.json().get('error','')}")
                return False
        except Exception as e:
            print(f"  Cannot reach server: {e}")
            return False

    def _headers(self):
        return {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}

    # ── Session ───────────────────────────────────────────────────────────────
    def start_session(self):
        try:
            r = requests.post(f"{SERVER_URL}/api/agent/session/start",
                              json={"date": datetime.datetime.now().strftime("%Y-%m-%d")},
                              headers=self._headers(), timeout=10)
            if r.status_code == 200:
                self.session_id = r.json()["session_id"]
                print(f"  Session started: #{self.session_id}")
        except Exception as e:
            print(f"  Session start failed: {e}")

    def end_session(self):
        if not self.session_id:
            return
        try:
            requests.post(f"{SERVER_URL}/api/agent/session/{self.session_id}/end",
                          headers=self._headers(), timeout=10)
        except Exception:
            pass

    # ── Permission check ──────────────────────────────────────────────────────
    def check_permission(self, app, category, title):
        try:
            r = requests.post(f"{SERVER_URL}/api/agent/check_permission",
                               json={"app": app, "category": category, "title": title},
                               headers=self._headers(), timeout=5)
            if r.status_code == 200:
                data = r.json()
                allowed = data.get("allowed", True)
                reason = data.get("reason", "")
                if not allowed:
                    print(f"  [BLOCKED] {app} — {reason}")
                return allowed, reason
        except Exception:
            pass
        return True, ""  # fail-open if server unreachable

    # ── Process termination ───────────────────────────────────────────────────
    def terminate_process_by_name(self, process_name):
        if not psutil:
            print("  [AUTO-CLOSE] psutil not installed. Cannot terminate process.")
            return
        print(f"  [AUTO-CLOSE] AI/Compliance flag raised. Automatically closing: {process_name}")
        closed = False
        for proc in psutil.process_iter(['name', 'pid']):
            try:
                if proc.info['name'].lower() == process_name.lower():
                    proc.terminate()
                    closed = True
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass
        if closed:
            print(f"  [AUTO-CLOSE] Successfully terminated process: {process_name}")
        else:
            print(f"  [AUTO-CLOSE] Failed to terminate {process_name} (process not found or access denied)")

    # ── Event send ────────────────────────────────────────────────────────────
    def send_event(self, app, title, category, duration, ts, screenshot=""):
        if not self.session_id:
            return
        try:
            requests.post(f"{SERVER_URL}/api/agent/event",
                          json={
                              "session_id":   self.session_id,
                              "app":          app,
                              "title":        title,
                              "category":     category,
                              "duration_sec": round(duration, 2),
                              "screenshot":   screenshot,
                              "timestamp":    datetime.datetime.fromtimestamp(ts).isoformat(),
                          },
                          headers=self._headers(), timeout=10)
        except Exception:
            pass  # store offline locally if needed

    # ── Flush ─────────────────────────────────────────────────────────────────
    def _flush(self, now):
        if self._current is None:
            return
        app, title   = self._current
        category     = get_category(app)
        duration     = now - self._since
        screenshot   = take_screenshot(self.token, app, self._since)
        self.send_event(app, title, category, duration, self._since, screenshot)

    # ── Tray ──────────────────────────────────────────────────────────────────
    def _setup_tray(self):
        if not TRAY_AVAILABLE:
            return
        try:
            def on_stop(icon, item): self._running = False; icon.stop()
            menu = pystray.Menu(
                pystray.MenuItem("Monitor Agent  ●  Running", lambda i,it: None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Stop Agent", on_stop),
            )
            self._tray = pystray.Icon("MonitorAgent", make_tray_icon(),
                                      "Monitor Agent — Running", menu)
            threading.Thread(target=self._tray.run, daemon=True).start()
            print("  Tray icon active.")
        except Exception as e:
            print(f"  Tray unavailable: {e}")

    # ── Main loop ─────────────────────────────────────────────────────────────
    def run(self):
        print("=" * 55)
        print("  Desktop Monitor Agent")
        print(f"  Server: {SERVER_URL}")
        print(f"  User:   {USERNAME}")
        print("=" * 55)

        if not self.login():
            print("  Exiting — cannot authenticate.")
            return

        self.start_session()
        self._setup_tray()
        self._running = True

        print("  Monitoring started. Ctrl-C to stop.\n")
        try:
            while self._running:
                now = time.time()
                app, title = get_active_window()

                if self._current != (app, title):
                    self._flush(now)
                    # Check permission for new app
                    category = get_category(app)
                    allowed, reason = self.check_permission(app, category, title)
                    ts_str   = datetime.datetime.now().strftime("%H:%M:%S")
                    status   = "" if allowed else f"  [BLOCKED: {reason}]"
                    print(f"[{ts_str}]  [{category}]  {app}  |  {title}{status}")
                    
                    if not allowed:
                        # Automatically terminate the program!
                        self.terminate_process_by_name(app)
                        # After termination, reset foreground state to avoid looping termination
                        self._current = ("Closed App", "Closed Window")
                    else:
                        self._current = (app, title)
                    
                    self._since   = now

                time.sleep(1)

        except KeyboardInterrupt:
            print("\n\nStopped.")
        finally:
            self._flush(time.time())
            self.end_session()
            if self._tray:
                try: self._tray.stop()
                except Exception: pass
            print("Session ended. Data saved to server.")

# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    if not SCREENSHOT_AVAILABLE:
        print("[!] pillow not installed — screenshots disabled.  pip install pillow")
    if not TRAY_AVAILABLE:
        print("[!] pystray not installed — tray icon disabled.   pip install pystray pillow")
    agent = DesktopAgent()
    agent.run()
