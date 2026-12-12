@echo off
rem Lanzador Windows para empleate bot (delega en el .ps1 de esta carpeta)
setlocal
powershell -ExecutionPolicy Bypass -File "%~dp0empleate-bot.ps1" %*
exit /b %ERRORLEVEL%
