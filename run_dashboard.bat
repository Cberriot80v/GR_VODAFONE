@echo off
REM Arranque local en Windows. Requiere haber creado el entorno: python -m venv .venv
cd /d %~dp0
call .venv\Scripts\activate
if not defined DATA_DIR set DATA_DIR=D:\GR_VODAFONE
streamlit run app.py
