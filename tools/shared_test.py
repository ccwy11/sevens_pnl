"""Start an isolated November dashboard from the Mac. Ctrl+C stops the session."""
import argparse
import base64
import io
from pathlib import Path
import subprocess
import sys
import zipfile

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
FILES = ("pnl_upload.py dashboard_access.py workspace_notes.py oriental.py oriental_checked.json brand_view.py november.py kitchen_insights.py finance.py corrections.py aliases.py reconciliation.py "
         "shared_review.py data/documents.json data/manual_entries.json "
         "data/hk_land_letters.json data/photo_screen.json").split()

# Keep branch credentials in memory. Only the listed files enter the temporary app.
BOOT = """
import os,sys,tempfile,zipfile,io,runpy
with tempfile.TemporaryDirectory() as d:
    with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as z:
        os.environ.update(SEVENS_SHARED_TEST='1', SEVENS_TEST_SPACE='shared',
                          BRANCH_DATABASE_URL=z.read('url').decode())
        for name in z.namelist():
            if name!='url': z.extract(name,d)
    prev=os.getcwd()
    os.chdir(d)
    sys.path.insert(0,d)
    try:
        sys.argv=['streamlit','run','pnl_upload.py','--server.address=127.0.0.1',
                  '--server.headless=true','--server.port=PORTNUM','--browser.gatherUsageStats=false']
        runpy.run_module('streamlit',run_name='__main__')
    finally: os.chdir(prev)
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("device", choices=["mac", "office"])
    office = parser.parse_args().device == "office"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            z.write(ROOT/name, name)
        roots = "data/receipt_roots.txt"
        if not office and (ROOT/roots).exists():
            z.write(ROOT/roots, roots)
        # Supply test-only credentials, never bundle the live access file.
        import secrets
        password = secrets.token_urlsafe(24)
        print("Temporary test admin password (this run only)", password)
        z.writestr(".env.access", "PNL_PASSWORD_ADMIN="+password)
        z.writestr("url", dotenv_values(ROOT/".env")["BRANCH_DATABASE_URL"])
    boot = BOOT.replace("PORTNUM", "8506" if office else "8505")
    cmd = [sys.executable, "-c", boot]
    if office:
        payload = base64.b64encode(boot.encode()).decode()
        python = r"C:\CODE\2.sevens_26v2\sevens_pnl\.venv\Scripts\python.exe"
        cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes",
               "-L", "127.0.0.1:8506:127.0.0.1:8506", "windows-server",
               f"""{python} -X utf8 -c "import base64;exec(base64.b64decode('{payload}'))" """]
    subprocess.run(cmd, input=buf.getvalue(), check=True)


if __name__ == "__main__":
    main()
