@echo off
cd /d "%~dp0"
.venv311\Scripts\python -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
pause
