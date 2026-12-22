from src.controller import MusicDownloaderController
from src.model import MediaManager
from src.services.config_service import ConfigService
import sys
from PySide6 import QtWidgets

from src.view_pyside import MusicDownloaderView

# TODO: Notificación del sistema al finalizar todas las descargas (opcional).


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)

    # Claves de Spotify opcionales: se leen sin bloquear el arranque.
    # Si faltan, la vista las pide al activar el filtro "Spotify".
    config_service = ConfigService()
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
