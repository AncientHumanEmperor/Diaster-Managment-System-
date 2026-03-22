@echo off
title RescueLink DisasterNet v6
color 0A
cls
echo.
echo  ==========================================
echo   RescueLink DisasterNet v6
echo  ==========================================
echo.
python --version >nul 2>&1
if errorlevel 1 (echo  [ERROR] Python not found! Install from python.org && pause & exit /b 1)
pip install flask --quiet 2>nul
echo.
echo  Admin (this PC) : http://localhost:5000/admin
echo  Field (same WiFi): http://YOUR_IP:5000/
echo  For GPS: C:\ngrok http 5000
echo.
python app.py
pause
