# Instala Media Downloader para el usuario actual (sin permisos de administrador)
# y crea accesos directos en el Escritorio y el menu Inicio.
param(
    [string]$Dest = "$env:LOCALAPPDATA\Programs\MediaDownloader",
    [string[]]$ShortcutDirs = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')),
    [switch]$NoLaunch
)
$ErrorActionPreference = 'Stop'
try {
    $exe = Join-Path $Dest 'MediaDownloader.exe'
    if (-not (Test-Path "$PSScriptRoot\MediaDownloader.exe")) {
        throw 'Falta MediaDownloader.exe junto al instalador. Descomprima el zip completo.'
    }
    if ($PSScriptRoot -ne $Dest) {
        if (Get-Process MediaDownloader -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) {
            throw 'Media Downloader esta abierto. Cierrelo y vuelva a instalar.'
        }
        Write-Host "Instalando en $Dest ..."
        # Solo se reemplaza lo del programa; las preferencias estan en otra carpeta.
        if (Test-Path "$Dest\_internal") { Remove-Item "$Dest\_internal" -Recurse -Force }
        New-Item -ItemType Directory -Force $Dest | Out-Null
        Copy-Item "$PSScriptRoot\*" $Dest -Recurse -Force
    }
    # El yt-dlp descargado antes podria ser mas viejo que el de esta version.
    Remove-Item "$env:LOCALAPPDATA\MediaDownloader\engine" -Recurse -Force -ErrorAction SilentlyContinue

    $shell = New-Object -ComObject WScript.Shell
    foreach ($dir in $ShortcutDirs) {
        $link = $shell.CreateShortcut((Join-Path $dir 'Media Downloader.lnk'))
        $link.TargetPath = $exe
        $link.WorkingDirectory = $Dest
        $link.Save()
    }
    Write-Host 'Listo. Acceso directo "Media Downloader" en el Escritorio y el menu Inicio.'
    if (-not $NoLaunch) { Start-Process $exe }
} catch {
    Write-Host "ERROR: $_" -ForegroundColor Red
    exit 1
}
