@echo off
chcp 65001 >nul
title Upload Digital Twin KIPP IKN ke GitHub
cd /d "%~dp0"
set "URL=https://github.com/astrellaprimaeugenia-cloud/digital-twin-kipp-ikn.git"

set "GIT="
where git >nul 2>nul && set "GIT=git"
if not defined GIT for %%P in ("C:\Program Files\Git\cmd\git.exe" "C:\Program Files (x86)\Git\cmd\git.exe" "%LOCALAPPDATA%\Programs\Git\cmd\git.exe" "D:\Anaconda\envs\spasial313\Library\cmd\git.exe" "D:\Anaconda\envs\spasial313\Library\bin\git.exe" "D:\Anaconda\envs\spasial313\Library\mingw64\bin\git.exe") do if not defined GIT if exist %%P set "GIT=%%~P"
if not defined GIT (
  echo Mencari Git di laptop... ^(bisa 1-2 menit^)
  for %%R in ("D:\Anaconda\envs\spasial313" "D:\Anaconda" "%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\.conda" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3" "D:\anaconda3" "C:\anaconda3" "%LOCALAPPDATA%" "C:\Program Files") do (
    if not defined GIT if exist %%R (
      for /f "delims=" %%G in ('where /r %%R git.exe 2^>nul') do if not defined GIT set "GIT=%%G"
    )
  )
)
if not defined GIT (
  echo Git tidak ditemukan. Kirim screenshot jendela ini ke Claude.
  pause & exit /b
)
echo Memakai Git: %GIT%

"%GIT%" rev-parse --git-dir >nul 2>nul
if errorlevel 1 (
  if exist ".git" (
    if exist ".git_rusak" rmdir /s /q ".git_rusak"
    ren ".git" ".git_rusak"
    echo Folder .git lama rusak, dipindah ke .git_rusak
  )
  "%GIT%" init
)
findstr /x /c:".git_rusak/" .gitignore >nul 2>nul || (echo.& echo .git_rusak/)>> .gitignore
"%GIT%" config user.name "astrellaprimaeugenia-cloud"
"%GIT%" config user.email "astrellaprimaeugenia-cloud@users.noreply.github.com"
"%GIT%" add -A
"%GIT%" commit -m "Digital Twin KIPP IKN: data, script, aplikasi web"
"%GIT%" branch -M main
"%GIT%" remote remove origin >nul 2>nul
"%GIT%" remote add origin %URL%
echo.
echo Mengunggah ke %URL%
echo Jika muncul jendela "Sign in to GitHub", pilih "Sign in with your browser" lalu izinkan.
"%GIT%" push -u origin main
if errorlevel 1 (
  echo.
  echo Upload GAGAL. Kirim screenshot jendela ini ke Claude.
  pause & exit /b
)
echo.
echo ============================================================
echo  BERHASIL diunggah. Kembali ke Claude untuk mengaktifkan web.
echo ============================================================
pause
