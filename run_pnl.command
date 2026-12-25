#!/bin/bash
# Double-click on the Mac to open the P&L page (http://localhost:8502).
cd "$(dirname "$0")"
./.venv/bin/python -m streamlit run pnl_upload.py --server.port 8502
