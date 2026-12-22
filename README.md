# Media Downloader

Aplicación de escritorio (PySide6/Qt) para buscar y descargar música (MP3) y videos (MP4) desde YouTube, con búsqueda opcional de metadatos en Spotify. Acepta nombre de canción, artista, URL de video o URL de playlist de YouTube.

## Estructura del Proyecto

```
Media-Downloader
├── MediaDownloader.py              # Punto de entrada (QApplication + wiring MVC)
├── requirements.txt
├── config/
│   └── app_config.json             # Preferencias (filtros, carpeta de descarga)
├── secret/
│   └── spotify_secrets.txt         # Client ID / Secret de Spotify (no versionado)
├── src/
│   ├── controller.py               # Orquesta búsqueda, cola y descargas paralelas
│   ├── model.py                    # Entidades Song + repositorio en memoria (MediaManager)
│   ├── view_pyside.py              # Interfaz Qt y workers en QThread
│   ├── services/
│   │   ├── media_providers.py      # yt-dlp (YouTube) y spotipy (Spotify)
│   │   ├── search_use_cases.py     # Búsqueda, deduplicación y caché
│   │   ├── download_use_cases.py   # Resolución de URL y descarga
│   │   ├── application_state.py    # Cola de descarga y caché LRU/TTL
│   │   └── config_service.py       # Persistencia de configuración y claves
│   └── types/index.py              # TypedDicts de resultados y cola
└── tests/                          # Tests pytest (sin red)
```

## Características

- Búsqueda por texto, URL de video o playlist de YouTube; Spotify opcional
- Descarga MP3 (con tags ID3 y carátula embebida) o MP4
- Descargas paralelas (máx. 5) con progreso por archivo y cancelación al cerrar
- Carpeta de descarga predeterminada recordada entre sesiones
- Actualización de yt-dlp desde la app (solo en modo script)

## Requisitos

- Python 3.10+
- **FFmpeg en el PATH** — necesario para MP3 y para unir video+audio en MP4

## Instalación

```
git clone <repository-url>
cd Media-Downloader
pip install -r requirements.txt
```

## Uso

```
python MediaDownloader.py
```

1. La ventana abre directamente. Spotify está desactivado por defecto; al marcar el filtro **Spotify** se piden las claves si no existen en `secret/spotify_secrets.txt`.
2. Busque, agregue resultados a la cola y pulse **Descargar**. La primera vez se pide la carpeta; luego se reutiliza (cambiable con **Carpeta de descarga…**).

## Tests

```
pip install pytest
pytest
```

## Licencia

MIT.
