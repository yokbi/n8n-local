@echo off
REM n8n sifreli yedek al (Windows). Ayrintilar: araclar\yedekle.ps1
REM   araclar\yedekle.bat               Google Drive\n8n-yedek klasorune
REM   araclar\yedekle.bat D:\n8n-yedek  baska bir klasore
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0yedekle.ps1" %*
set KOD=%errorlevel%
REM Cift tiklayarak acildiysa pencere hemen kapanmasin.
echo %cmdcmdline% | find /i "/c" >nul && pause
exit /b %KOD%
