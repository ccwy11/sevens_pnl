#!/bin/bash
# Double-click on the Mac to open the dashboard (http://localhost:8501).
cd "$(dirname "$0")"
./.venv/bin/python -m streamlit run dashboard.py
