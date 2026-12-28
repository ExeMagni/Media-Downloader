from src import runtime

if runtime.FROZEN:
    runtime.activate_engine()  # antes de importar yt_dlp

from src.controller import MusicDownloaderController
from src.model import MediaManager
from src.services.config_service import ConfigService
import sys
from pathlib import Path
from PySide6 import QtGui, QtWidgets

from src.view_pyside import MusicDownloaderView

# TODO: Notificación del sistema al finalizar todas las descargas (opcional).


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    icon_root = Path(__file__).resolve().parent  # en el .exe es _internal
    app.setWindowIcon(QtGui.QIcon(str(icon_root / "assets" / "icon.ico")))

    # Claves de Spotify opcionales: se leen sin bloquear el arranque.
    # Si faltan, la vista las pide al activar el filtro "Spotify".
    config_service = ConfigService(
        str(runtime.DATA_DIR / ConfigService.DEFAULT_CONFIG_FILE),
        str(runtime.DATA_DIR / ConfigService.DEFAULT_SECRETS_FILE))
    client_id, client_secret = config_service.load_spotify_credentials()

    model = MediaManager()
    controller = MusicDownloaderController(
        model,
        client_id,
        client_secret,
        enable_spotify=False,
        enable_cover=False,
        enable_youtube=True,
        config_service=config_service,
    )
    # Cargar preferencias guardadas
    controller.load_search_preferences()

    # Crear la ventana principal (la vista se encargará de mostrarla)
    view = MusicDownloaderView(controller)
    view.show()

    # Finalizar correctamente tareas activas al cerrar la aplicación
    app.aboutToQuit.connect(controller.cancel_all_downloads)

    sys.exit(app.exec())
