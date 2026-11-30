from .board import (
    BitDogLab,
    BitDogLabError,
    BoardNotFoundError,
    COLORS,
    find_port,
    find_ports,
    list_boards,
)
from .matrix import ANIMATIONS, IMAGES
from .notes import NOTES, REST, note_to_freq
from .sfx import MELODIES, SFX

__version__ = "1.0.0"

__all__ = [
    "ANIMATIONS",
    "BitDogLab",
    "BitDogLabError",
    "BoardNotFoundError",
    "COLORS",
    "IMAGES",
    "MELODIES",
    "NOTES",
    "REST",
    "SFX",
    "find_port",
    "find_ports",
    "list_boards",
    "note_to_freq",
    "__version__",
]
