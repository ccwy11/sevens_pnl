"""Run inside Streamlit Cloud or launch a loopback-only dashboard from Python."""
import os
from pathlib import Path
import subprocess
import sys

def launch_local():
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


if __name__ == "__main__":
    from streamlit.runtime import exists

    if exists():
        # Cloud has already started Streamlit. Keep page globals session-local.
        import runpy

        if os.getenv("SEVENS_PNL_LIVE") != "1" or os.getenv("SEVENS_SHARED_TEST") == "1":
            import streamlit as st
            st.error('Set SEVENS_PNL_LIVE = "1" and disable test mode in Streamlit Secrets.')
            st.stop()
        runpy.run_path(str(Path(__file__).with_name("pnl_upload.py")), run_name="__main__")
    else:
        launch_local()
