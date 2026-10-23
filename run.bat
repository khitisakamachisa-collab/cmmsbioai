@echo off
REM === CMD 1: Backend ===
start cmd /k "cd /d D:\cmmsbioai\backend && call venv\Scripts\activate && python -m uvicorn main:app --reload"

REM === CMD 2: Frontend ===
start cmd /k "cd /d D:\cmmsbioai\frontend && npm run dev"
