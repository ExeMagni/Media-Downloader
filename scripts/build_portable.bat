@echo off
REM Genera dist\MediaDownloader\ (programa + instalador) y el zip versionado.
REM Uso: doble clic, o scripts\build_portable.bat desde cualquier carpeta.
cd /d "%~dp0.."
set PYTHON=.venv\Scripts\python.exe

REM Un .venv copiado de otra PC no arranca: se rehace.
"%PYTHON%" -c "" >nul 2>&1
if errorlevel 1 (
    echo Creando entorno virtual...
    python -m venv --clear .venv || exit /b 1
)
"%PYTHON%" -m pip install -q --disable-pip-version-check -U -r requirements-dev.txt || exit /b 1

"%PYTHON%" -m PyInstaller --noconfirm --onedir --windowed --name MediaDownloader ^
    --specpath build --icon "%CD%\assets\icon.ico" --add-data "%CD%\assets\icon.ico;assets" ^
    --add-binary "%CD%\.venv\Scripts\deno.exe;." --collect-all yt_dlp_ejs ^
    --collect-all imageio_ffmpeg MediaDownloader.py
if errorlevel 1 (
    echo ERROR: fallo PyInstaller. Si el programa esta abierto, cierrelo.
    exit /b 1
)

copy /Y "scripts\Instalar.bat" "dist\MediaDownloader\" >nul || exit /b 1
copy /Y "scripts\instalar.ps1" "dist\MediaDownloader\" >nul || exit /b 1
"%PYTHON%" scripts\make_zip.py || exit /b 1

echo.
echo Para instalar en esta PC: dist\MediaDownloader\Instalar.bat
