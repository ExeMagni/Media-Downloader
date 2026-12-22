# Contratos de los dicts que circulan entre servicios, controller y vista.
from typing import List, Optional, TypedDict


class SearchResult(TypedDict, total=False):
    """Resultado de búsqueda (model.search, providers, search_use_cases)."""
    type: str
    title: str
    artist: str
    url: str
    youtube_url: str
    result_id: Optional[str]
    source: str  # 'YouTube' | 'Spotify' | 'Local'
    cover_url: Optional[str]


class QueueItem(TypedDict):
    """Elemento de la cola de descarga (controller._build_display_item)."""
    artist: str
    title: str
    format: str  # 'mp3' | 'mp4'
    display: str
    youtube_url: str
    result_id: Optional[str]


SearchResults = List[SearchResult]
