"""Read the November dashboard with the current local edits. Never click save."""
from pathlib import Path
from streamlit.testing.v1 import AppTest
app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"pnl_upload.py")).run(timeout=60)
if app.exception: raise RuntimeError([x.message for x in app.exception])
print([(x.label,x.value) for x in app.metric][:8])
print([x.value for x in app.info][:3])
print([x.value for x in app.error][:3])
for t in app.table:
 print(t.value.to_string()[:720])
assert not app.error and any('219,388' in x.value for x in app.metric)
