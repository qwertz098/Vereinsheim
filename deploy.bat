@echo off
rem ---------------------------------------------------------------------------------------------------------------
rem  deploy.bat - fetch the newest state of the repository, build the container images and push them to a Docker
rem  registry (registry:2) at host:port.
rem  From the template in qwertz098/Konventionen.
rem
rem    deploy.bat                    asks for host and port (Enter on the host: build only)
rem    deploy.bat <host> [port]      no questions, the port is 5000 by default
rem    deploy-verknuepfung.bat       desktop shortcut that calls "deploy.bat <host> <port>"
rem    set NO_PULL=1                 build the code as it is, without git
rem    set NO_PAUSE=1                do not wait for a key at the end (calls from other scripts)
rem
rem  Pushed are the services of the compose file that have a "build:" section, each as :latest and :<commit>.
rem  Their image must read  image: ${REGISTRY:-local}/<project>-<service>:${TAG:-latest}
rem  (README of qwertz098/Konventionen, section 3). Needs Git for Windows and Docker Desktop.
rem  Not needed for the published images: GitHub builds ghcr.io/qwertz098/vereinsheim-app on every push to main (amd64 and
rem  arm64); on the server REGISTRY=ghcr.io/qwertz098 and TAG=v1 in .env are enough (docs/ops/updates.md).
rem ---------------------------------------------------------------------------------------------------------------
setlocal EnableExtensions DisableDelayedExpansion

rem --- Project settings ------------------------------------------------------------------------------------------
set "APP_NAME=Vereinsheim"
set "REPO_URL=https://github.com/qwertz098/Vereinsheim.git"
set "BRANCH=main"
rem COMPOSE_FILE is read by docker compose itself.
set "COMPOSE_FILE=compose.yaml;compose.vpn.yaml"
set "DEFAULT_PORT=5000"
rem ---------------------------------------------------------------------------------------------------------------

cd /d "%~dp0"
if "%~1"==":updated" (
  set "REG_HOST=%~2"
  set "REG_PORT=%~3"
  goto run
)
set "REG_HOST=%~1"
set "REG_PORT=%~2"
rem Started without a target (double-click): ask for it. The updated script inherits INTERACTIVE.
set "INTERACTIVE="
if not defined REG_HOST set "INTERACTIVE=1"

if /i "%NO_PULL%"=="1" (
  echo NO_PULL=1: baue den Code, wie er ist.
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
      echo Mit NO_PULL=1 wird der vorhandene Stand gebaut.
      if not defined NO_PAUSE pause
      exit /b 1
    )
  )
  call "%~f0" :updated %1 %2
  if errorlevel 1 exit /b 1
  exit /b 0
)

:run
docker info >nul 2>&1
if errorlevel 1 (
  echo Docker antwortet nicht: bitte zuerst Docker Desktop starten.
  goto fail
)
if not exist "compose.yaml" (
  echo compose.yaml fehlt in "%CD%".
  goto fail
)

set "COMMIT="
for /f %%c in ('git rev-parse --short HEAD 2^>nul') do set "COMMIT=%%c"
if defined COMMIT for /f "delims=" %%c in ('git log -1 --format^="%%h %%ad %%s" --date^=short') do echo Stand: %%c

rem Only services that are built here are pushed; images like postgres come from their own registry.
set "SERVICES="
for /f "delims=" %%s in ('powershell -NoProfile -Command "(docker compose config --format json | ConvertFrom-Json).services.PSObject.Properties | Where-Object { $_.Value.build } | ForEach-Object { $_.Name }"') do call set "SERVICES=%%SERVICES%% %%s"
if not defined SERVICES (
  echo In %COMPOSE_FILE% hat kein Dienst einen build-Abschnitt, es gibt nichts zu bauen.
  goto fail
)
echo Dienste:%SERVICES%

rem Where to: ask before building, so the rest runs without questions.
echo.
if not defined REG_HOST set /p "REG_HOST=Registry, IP oder Hostname (Enter = nur bauen): "
if defined REG_HOST if not defined REG_PORT if defined INTERACTIVE set /p "REG_PORT=Port [%DEFAULT_PORT%]: "
if not defined REG_PORT set "REG_PORT=%DEFAULT_PORT%"
if not defined REG_HOST (
  set "REGISTRY=local"
  goto build
)
set "REGISTRY=%REG_HOST%:%REG_PORT%"

rem Is it a registry, and does it speak HTTP or HTTPS? /v2/ answers 200, or 401 when it wants a login.
call :probe http
if not "%CODE%"=="200" if not "%CODE%"=="401" call :probe https
if not "%CODE%"=="200" if not "%CODE%"=="401" (
  echo Unter %REGISTRY% antwortet keine Docker-Registry ^(HTTP-Status %CODE%^). Adresse, Port und Firewall pruefen.
  goto fail
)
echo Registry %REGISTRY% antwortet ueber %SCHEME%.
if "%CODE%"=="401" echo Sie verlangt eine Anmeldung: wird der Push abgelehnt, einmal "docker login %REGISTRY%" ausfuehren.
if "%SCHEME%"=="http" (
  call :check_insecure
  if errorlevel 1 goto fail
)

:build
rem REGISTRY and TAG from the environment fill in the image names of the compose file.
set "TAG=latest"
echo.
echo Baue%SERVICES% ...
docker compose build --pull%SERVICES%
if errorlevel 1 goto fail
if "%REGISTRY%"=="local" (
  echo.
  echo Gebaut, nichts hochgeladen.
  goto done
)

echo.
echo Lade nach %REGISTRY% hoch ^(:latest^) ...
docker compose push%SERVICES%
if errorlevel 1 goto push_failed
if not defined COMMIT goto pushed
rem Same images once more under the commit tag; the build comes from the cache.
set "TAG=%COMMIT%"
docker compose build --quiet%SERVICES%
if errorlevel 1 goto fail
echo Lade nach %REGISTRY% hoch ^(:%COMMIT%^) ...
docker compose push%SERVICES%
if errorlevel 1 goto push_failed

:pushed
echo.
if defined COMMIT (echo Fertig: die Images liegen in %REGISTRY% mit den Tags latest und %COMMIT%.) else (echo Fertig: die Images liegen in %REGISTRY% mit dem Tag latest.)
echo Anzeigen: curl.exe -s %SCHEME%://%REGISTRY%/v2/_catalog
echo Auf dem Server in .env: REGISTRY=%REGISTRY%   ^(TAG=%COMMIT% legt genau diesen Stand fest^)
echo   docker compose pull
echo   docker compose up -d --force-recreate

if not defined INTERACTIVE goto done
if not exist "%~dp0deploy-verknuepfung.bat" goto done
echo.
choice /c JN /m "Verknuepfung auf dem Desktop fuer %REGISTRY% anlegen"
if errorlevel 2 goto done
set "NO_PAUSE_OUTER=%NO_PAUSE%"
set "NO_PAUSE=1"
call "%~dp0deploy-verknuepfung.bat" %REG_HOST% %REG_PORT%
set "NO_PAUSE=%NO_PAUSE_OUTER%"

:done
echo.
if not defined NO_PAUSE pause
exit /b 0

:push_failed
echo.
echo Hochladen nach %REGISTRY% hat nicht geklappt.
echo Moegliche Ursachen: Anmeldung fehlt ^(docker login %REGISTRY%^), oder die Registry spricht nur HTTP und steht in
echo Docker Desktop nicht unter Settings ^> Docker Engine bei "insecure-registries": ["%REGISTRY%"].
:fail
echo.
echo Abgebrochen, siehe Meldung oben.
if not defined NO_PAUSE pause
exit /b 1

rem ---------------------------------------------------------------------------------------------------------------

:probe
set "SCHEME=%~1"
set "CODE=000"
curl.exe -s -k -o nul -w "%%{http_code}" --max-time 10 "%~1://%REGISTRY%/v2/" > "%TEMP%\deploy-probe.txt" 2>nul
for /f "usebackq" %%c in ("%TEMP%\deploy-probe.txt") do set "CODE=%%c"
del "%TEMP%\deploy-probe.txt" 2>nul
exit /b 0

:check_insecure
rem Docker pushes over plain HTTP only to registries it lists as insecure (localhost and 127.0.0.0/8 always).
if /i "%REG_HOST%"=="localhost" exit /b 0
if "%REG_HOST:~0,4%"=="127." exit /b 0
docker info 2>nul | findstr /c:"%REGISTRY%" >nul
if not errorlevel 1 exit /b 0
echo.
echo %REGISTRY% spricht nur HTTP, und Docker auf diesem Rechner fuehrt sie nicht als unsichere Registry.
echo Der Push wuerde abgelehnt. In Docker Desktop unter Settings ^> Docker Engine eintragen:
echo     "insecure-registries": ["%REGISTRY%"]
echo dann "Apply ^& restart". Der Server, der die Images zieht, braucht denselben Eintrag in /etc/docker/daemon.json.
set "ANSWER="
set /p "ANSWER=Trotzdem versuchen? [j/N] "
if /i "%ANSWER%"=="j" exit /b 0
exit /b 1
