"""Launch a loopback-only production dashboard using this machine's existing config."""
import os
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    office = sys.platform == "win32"
    source = root.parent / "sevens_pnl" if office and root.name == "pnl_live" else root
    if not (source / ".env").is_file():
        raise SystemExit("Missing P&L .env")
    env = dict(os.environ, SEVENS_PNL_LIVE="1", SEVENS_SHARED_TEST="0",
               SEVENS_PNL_CONFIG=str(source / ".env"))
    subprocess.run([sys.executable, "-m", "streamlit", "run", "pnl_upload.py",
                    "--server.address=127.0.0.1", "--server.headless=true",
                    "--server.port=8508" if office else "--server.port=8507"],
                   cwd=root, env=env, check=True)
