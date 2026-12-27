"""Read the November dashboard with the current local edits. Never click save."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dashboard_access import credentials
from streamlit.testing.v1 import AppTest
app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"pnl_upload.py")).run(timeout=60)
if len(app.text_input) == 2 and not app.metric:
    app.text_input[0].input("admin")
    app.text_input[1].input(credentials()["admin"])
    app.button[0].click().run(timeout=150)
if app.exception: raise RuntimeError([x.message for x in app.exception])
print([(x.label,x.value) for x in app.metric][:8])
print([x.value for x in app.info][:3])
print([x.value for x in app.error][:3])
for t in app.table:
 print(t.value.to_string()[:720])
assert not app.error and any('198,725' in x.value for x in app.metric)
