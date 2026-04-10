from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

if getattr(sys, "frozen", False):
    APP_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    APP_DIR = Path(__file__).resolve().parent

APP_FILE = APP_DIR / "app.py"
PORT = int(os.environ.get("ELITEAGENT_PORT", "8501"))
TITLE = "EliteAgent"


def is_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def open_browser_when_ready(port: int) -> None:
    url = f"http://127.0.0.1:{port}"
    for _ in range(120):
        if is_port_open(port):
            webbrowser.open(url)
            return
        time.sleep(0.5)


if __name__ == "__main__":
    os.chdir(APP_DIR)

    try:
        from streamlit_desktop_app import start_desktop_app

        start_desktop_app(
            str(APP_FILE),
            title=TITLE,
            width=1480,
            height=960,
            options={
                "server.port": PORT,
                "server.headless": True,
                "server.fileWatcherType": "none",
                "browser.gatherUsageStats": False,
                "theme.base": "dark",
                "theme.primaryColor": "#7B61FF",
                "theme.backgroundColor": "#0A0A1A",
                "theme.secondaryBackgroundColor": "#141A33",
                "theme.textColor": "#F6F7FB",
            },
        )
        sys.exit(0)
    except Exception:
        pass

    browser_thread = threading.Thread(target=open_browser_when_ready, args=(PORT,), daemon=True)
    browser_thread.start()

    import streamlit.web.cli as stcli

    sys.argv = [
        "streamlit",
        "run",
        str(APP_FILE),
        "--server.port",
        str(PORT),
        "--server.headless",
        "true",
        "--browser.gatherUsageStats",
        "false",
        "--server.fileWatcherType",
        "none",
        "--theme.base",
        "dark",
        "--theme.primaryColor",
        "#7B61FF",
        "--theme.backgroundColor",
        "#0A0A1A",
        "--theme.secondaryBackgroundColor",
        "#141A33",
        "--theme.textColor",
        "#F6F7FB",
    ]
    sys.exit(stcli.main())
