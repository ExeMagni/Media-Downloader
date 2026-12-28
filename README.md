# Media Downloader

Aplicación de escritorio (PySide6/Qt) para buscar y descargar música (MP3) y videos (MP4) desde YouTube, con búsqueda opcional de metadatos en Spotify. Acepta nombre de canción, artista, URL de video o URL de playlist de YouTube.

## Estructura del Proyecto

```
Media-Downloader
├── MediaDownloader.py              # Punto de entrada (QApplication + wiring MVC)
├── requirements.txt               # requirements-dev.txt agrega pytest y PyInstaller
├── assets/icon.ico
├── scripts/                       # Build portable, zip e instalador
├── config/
│   └── app_config.json             # Preferencias (se crea sola, no versionada)
├── secret/
│   └── spotify_secrets.txt         # Client ID / Secret de Spotify (no versionado)
├── src/
│   ├── controller.py               # Orquesta búsqueda, cola y descargas paralelas
│   ├── model.py                    # Entidades Song + repositorio en memoria (MediaManager)
│   ├── view_pyside.py              # Interfaz Qt y workers en QThread
│   ├── runtime.py                  # Rutas, FFmpeg/Deno incluidos y actualización de yt-dlp
│   ├── version.py                  # Versión (título y nombre del zip)
│   ├── services/
│   │   ├── media_providers.py      # yt-dlp (YouTube) y spotipy (Spotify)
│   │   ├── direct_download.py      # Archivos .mp4 enlazados, en partes paralelas
│   │   ├── search_use_cases.py     # Búsqueda, deduplicación y caché
│   │   ├── download_use_cases.py   # Resolución de URL y descarga
│   │   ├── application_state.py    # Cola de descarga y caché LRU/TTL
│   │   └── config_service.py       # Persistencia de configuración y claves
│   └── types/index.py              # TypedDicts de resultados y cola
└── tests/                          # Tests pytest (sin red)
```

## Características

- Búsqueda por texto, URL de video o playlist de YouTube; Spotify opcional
- Descarga directa: pegar la URL y Enter, sin buscar
- Enlaces a un archivo `.mp4`: se bajan en 8 partes paralelas, con reintentos
- Descarga MP3 (con tags ID3 y carátula embebida) o MP4 (H.264 + AAC, hasta 1080p en YouTube)
- Descargas paralelas (máx. 5) con progreso por archivo y cancelación al cerrar
- Carpeta de descarga predeterminada recordada entre sesiones
- Actualización de yt-dlp desde la app, también en la versión instalada

## Requisitos

- Para usar el programa instalado: ninguno (FFmpeg y Deno vienen incluidos)
- Para desarrollar o generar el instalador: Python 3.11+

## Instalación

1. Descomprimir `MediaDownloader-VX.Y.Z.zip`.
2. Doble clic en `Instalar.bat`. No pide permisos de administrador: copia el programa a
   `%LOCALAPPDATA%\Programs\MediaDownloader`, crea accesos directos en el Escritorio y el
   menú Inicio, y lo abre.

Para actualizar, repetir con el zip nuevo (con el programa cerrado). Las preferencias se guardan
en `%LOCALAPPDATA%\MediaDownloader` y se conservan. Para desinstalar, borrar esas dos carpetas y
los accesos directos.

### Generar el instalador

Cambiar `VERSION` en `src/version.py` y ejecutar `scripts\build_portable.bat`. Crea el `.venv` si
hace falta y deja `dist\MediaDownloader\` y el zip.

### Desde el código

```
pip install -r requirements.txt
python MediaDownloader.py
```

## Uso

**Rápido:** copiar la URL de YouTube, abrir el programa (la pega solo), elegir MP3 o MP4 y Enter.
El formato elegido se recuerda.

**Si una descarga de YouTube falla:** pulsar **Actualizar yt-dlp** y reabrir el programa.

1. La ventana abre directamente. Spotify está desactivado por defecto; al marcar el filtro **Spotify** se piden las claves si no están guardadas.
2. Busque, agregue resultados a la cola y pulse **Descargar**. Se guarda en Descargas, salvo que se elija otra con **Carpeta de descarga…**.

## Tests

```
pip install -r requirements-dev.txt
pytest
```

## Licencia

[MIT](LICENSE).
