@echo off
title SplitSync - Python Streamlit App
echo ========================================================
echo Starting SplitSync (Python + Streamlit)
echo ========================================================
echo.
cd /d "%~dp0"
streamlit run app.py
pause
