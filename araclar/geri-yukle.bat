@echo off
REM n8n sifreli yedegini bu bilgisayara geri yukle (Windows). Ayrintilar: araclar\geri-yukle.ps1
REM   araclar\geri-yukle.bat                     Google Drive\n8n-yedek icindeki en yeni yedek
REM   araclar\geri-yukle.bat D:\n8n-yedek-....enc  belirli bir yedek
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0geri-yukle.ps1" %*
set KOD=%errorlevel%
REM Cift tiklayarak acildiysa pencere hemen kapanmasin.
echo %cmdcmdline% | find /i "/c" >nul && pause
exit /b %KOD%
