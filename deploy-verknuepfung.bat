@echo off
rem ---------------------------------------------------------------------------------------------------------------
rem  deploy-verknuepfung.bat - ask once for registry host and port and put a shortcut on the desktop that runs
rem  "deploy.bat <host> <port>", so a double-click deploys the current state without typing.
rem  From the template in qwertz098/Konventionen; lies next to deploy.bat.
rem
rem    deploy-verknuepfung.bat                   asks for host and port
rem    deploy-verknuepfung.bat <host> [port]     no questions (deploy.bat calls it like this)
rem
rem  Run it once per target; each target gets its own shortcut.
rem ---------------------------------------------------------------------------------------------------------------
setlocal EnableExtensions DisableDelayedExpansion

rem --- Project settings ------------------------------------------------------------------------------------------
set "APP_NAME=Vereinsheim"
set "DEFAULT_PORT=5000"
rem ---------------------------------------------------------------------------------------------------------------

set "SCRIPT_DIR=%~dp0"
if not exist "%SCRIPT_DIR%deploy.bat" (
  echo deploy.bat fehlt neben dieser Datei ^("%SCRIPT_DIR%"^).
  goto fail
)

set "REG_HOST=%~1"
set "REG_PORT=%~2"
if not defined REG_HOST set /p "REG_HOST=Registry, IP oder Hostname: "
if not defined REG_HOST (
  echo Keine Adresse angegeben, keine Verknuepfung angelegt.
  goto fail
)
if not defined REG_PORT set /p "REG_PORT=Port [%DEFAULT_PORT%]: "
if not defined REG_PORT set "REG_PORT=%DEFAULT_PORT%"

rem Values go to PowerShell through the environment, so quotes and apostrophes in paths do no harm.
set "LNK_NAME=%APP_NAME% deployen nach %REG_HOST%-%REG_PORT%.lnk"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$desk = [Environment]::GetFolderPath('Desktop');" ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $desk $env:LNK_NAME));" ^
  "$s.TargetPath = Join-Path $env:SCRIPT_DIR 'deploy.bat';" ^
  "$s.Arguments = $env:REG_HOST + ' ' + $env:REG_PORT;" ^
  "$s.WorkingDirectory = $env:SCRIPT_DIR;" ^
  "$s.Description = $env:APP_NAME + ': neuesten Stand bauen und nach ' + $env:REG_HOST + ':' + $env:REG_PORT + ' hochladen';" ^
  "$s.Save(); Write-Host ('Verknuepfung angelegt: ' + (Join-Path $desk $env:LNK_NAME))"
if errorlevel 1 (
  echo Die Verknuepfung konnte nicht angelegt werden, siehe Meldung oben.
  goto fail
)
if not defined NO_PAUSE pause
exit /b 0

:fail
if not defined NO_PAUSE pause
exit /b 1
