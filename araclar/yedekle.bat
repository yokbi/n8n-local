@echo off
REM n8n sifreli yedek al (Windows). Ayrintilar: araclar\yedekle.ps1
REM   araclar\yedekle.bat               GitHub n8n-yedek deposuna
REM   araclar\yedekle.bat E:\n8n-yedek  USB bellege
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0yedekle.ps1" %*
set KOD=%errorlevel%
REM Cift tiklayarak acildiysa pencere hemen kapanmasin.
echo %cmdcmdline% | find /i "/c" >nul && pause
exit /b %KOD%
