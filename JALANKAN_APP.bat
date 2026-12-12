@echo off
title Server Digital Twin KIPP (app utama) (jangan ditutup)
cd /d "%~dp0app"

set "PY="
if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
if not defined PY if exist "%USERPROFILE%\miniconda3\python.exe" set "PY=%USERPROFILE%\miniconda3\python.exe"
if not defined PY if exist "C:\ProgramData\anaconda3\python.exe" set "PY=C:\ProgramData\anaconda3\python.exe"
if not defined PY if exist "C:\Program Files\QGIS 3.44.9\apps\Python312\python.exe" set "PY=C:\Program Files\QGIS 3.44.9\apps\Python312\python.exe"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo Python tidak ditemukan. Kirim screenshot jendela ini ke Claude.
  pause
  exit /b
)

echo Memakai Python: %PY%
echo.
echo Server jalan di http://localhost:8000
echo JANGAN TUTUP JENDELA INI selama web dibuka.
echo.
start "" http://localhost:8000
"%PY%" -m http.server 8000
pause
