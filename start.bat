@echo off
rem ---------------------------------------------------------------------------------------------------------------
rem  start.bat - fetch the newest state of the repository, update dependencies and start the application.
rem  From the template in qwertz098/Konventionen.
rem
rem    start.bat               update, rebuild the containers, start, open the browser
rem    set NO_PULL=1           start the code as it is, without git
rem    set NO_PAUSE=1          do not wait for a key at the end (calls from other scripts)
rem
rem  Copied alone into an empty folder, it sets up the checkout there.
rem  Needs Git for Windows and Docker Desktop.
rem ---------------------------------------------------------------------------------------------------------------
setlocal EnableExtensions DisableDelayedExpansion

rem --- Project settings ------------------------------------------------------------------------------------------
set "APP_NAME=Vereinsheim"
set "REPO_URL=https://github.com/qwertz098/Vereinsheim.git"
set "BRANCH=main"
rem The administration (port 8443); Caddy uses its own certificate for localhost, the browser asks once.
set "APP_URL=https://localhost:8443/admin"
set "HEALTH_URL=https://localhost:8443/health"
rem ---------------------------------------------------------------------------------------------------------------

cd /d "%~dp0"
if "%~1"==":updated" goto run
if /i "%NO_PULL%"=="1" (
  echo NO_PULL=1: starte den Code, wie er ist.
  goto run
)
git --version >nul 2>&1
if errorlevel 1 (
  echo Git fehlt: bitte Git for Windows installieren ^(https://git-scm.com^), oder NO_PULL=1 setzen.
  goto fail
)

rem git may replace this very file while cmd reads it line by line from disk. A block is read whole before it runs,
rem so fetching and starting the updated script happen inside one block.
(
  if not exist ".git" (
    echo Richte "%CD%" als Checkout von %REPO_URL% ein ...
    git init -q
    git remote add origin "%REPO_URL%"
    git fetch origin %BRANCH%
    if errorlevel 1 (
      echo Holen hat nicht geklappt: Adresse, Netz und GitHub-Anmeldung pruefen.
      if not defined NO_PAUSE pause
      exit /b 1
    )
    git checkout -q -f -B %BRANCH% origin/%BRANCH%
    if errorlevel 1 (
      echo Auschecken hat nicht geklappt, siehe Meldung oben.
      if not defined NO_PAUSE pause
      exit /b 1
    )
  ) else (
    echo Hole den neuesten Stand von %BRANCH% ...
    git pull --ff-only origin %BRANCH%
    if errorlevel 1 (
      echo Aktualisieren hat nicht geklappt. Lokale Aenderungen? "git status" zeigt sie.
      echo Mit NO_PULL=1 startet der vorhandene Stand.
      if not defined NO_PAUSE pause
      exit /b 1
    )
  )
  call "%~f0" :updated
  if errorlevel 1 exit /b 1
  exit /b 0
)

:run
for /f "delims=" %%c in ('git log -1 --format^="%%h %%ad %%s" --date^=short 2^>nul') do echo Stand: %%c

call :ensure_docker
if errorlevel 1 goto fail

if not exist ".env" if exist ".env.example" (
  echo Keine .env gefunden, lege sie aus .env.example an. Bitte die Werte darin pruefen.
  copy /y ".env.example" ".env" >nul
)
call :fill_secrets
if errorlevel 1 goto fail

rem Dependencies live in the images: pull current base images, rebuild, start.
rem Without containers replace the next lines, e.g. "npm ci" + "npm run start" or "uv sync" + "uv run <app>".
echo Hole aktuelle Images ...
docker compose pull --ignore-buildable --quiet
if errorlevel 1 echo Images konnten nicht geholt werden ^(offline?^), nehme die vorhandenen.
echo Baue %APP_NAME% ...
docker compose build --pull
if errorlevel 1 goto fail
docker compose up -d --remove-orphans
if errorlevel 1 goto fail

call :wait_health
start "" "%APP_URL%"
echo %APP_NAME% laeuft: %APP_URL%   ^(beenden: docker compose down^)
if not defined NO_PAUSE timeout /t 5 >nul
exit /b 0

:fail
echo.
echo Abgebrochen, siehe Meldung oben.
if not defined NO_PAUSE pause
exit /b 1

rem ---------------------------------------------------------------------------------------------------------------

:ensure_docker
docker info >nul 2>&1
if not errorlevel 1 exit /b 0
where docker >nul 2>&1
if errorlevel 1 (
  echo Docker fehlt: bitte Docker Desktop installieren.
  exit /b 1
)
if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
echo Warte auf Docker Desktop ...
for /l %%i in (1,1,60) do (
  timeout /t 2 /nobreak >nul
  docker info >nul 2>&1
  if not errorlevel 1 exit /b 0
)
echo Docker Desktop antwortet nicht. Bitte von Hand starten und start.bat erneut ausfuehren.
exit /b 1

:wait_health
if not defined HEALTH_URL exit /b 0
echo Warte, bis %APP_NAME% antwortet ...
for /l %%i in (1,1,60) do (
  rem -k: locally Caddy answers with its own certificate authority, which curl does not know.
  curl.exe -fsk -o nul --max-time 2 "%HEALTH_URL%" >nul 2>&1
  if not errorlevel 1 exit /b 0
  timeout /t 2 /nobreak >nul
)
echo %APP_NAME% antwortet noch nicht ^(%HEALTH_URL%^), oeffne den Browser trotzdem. Logs: docker compose logs
exit /b 0

:fill_secrets
rem The app does not start without VH_DATA_KEY. Fill an empty one (and an empty first administrator password) with
rem random values from the system's cryptographic generator; the password is shown once.
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$f = '.env'; $t = Get-Content -Raw $f; $rng = [Security.Cryptography.RandomNumberGenerator]::Create();" ^
  "function R($n) { $b = New-Object byte[] $n; $rng.GetBytes($b); [Convert]::ToBase64String($b).Replace('+','-').Replace('/','_') }" ^
  "if ($t -match '(?m)^VH_DATA_KEY=\s*$') { $t = $t -replace '(?m)^VH_DATA_KEY=\s*$', ('VH_DATA_KEY=' + (R 32)); Write-Host 'VH_DATA_KEY angelegt. Bitte eine Kopie der .env sicher aufbewahren: ohne den Schluessel sind die IBANs nicht lesbar.' }" ^
  "if ($t -match '(?m)^VH_ADMIN_PASSWORD=\s*$') { $p = (R 12).TrimEnd('='); $t = $t -replace '(?m)^VH_ADMIN_PASSWORD=\s*$', ('VH_ADMIN_PASSWORD=' + $p); Write-Host ('Erstes Passwort fuer den Login admin: ' + $p + '  (in der App unter Einstellungen > Mein Konto aendern)') }" ^
  "Set-Content -NoNewline -Path $f -Value $t"
if errorlevel 1 (
  echo Die Schluessel in .env konnten nicht angelegt werden, siehe Meldung oben.
  exit /b 1
)
exit /b 0
