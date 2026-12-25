#!/bin/bash
cd "$(dirname "$0")" || exit 1
runtime=python3
if [ -x .venv/bin/python ]; then runtime=.venv/bin/python; fi
exec "$runtime" -m streamlit run pnl_upload.py --server.address 127.0.0.1 --server.port 8503 --server.headless false
