from dataclasses import dataclass


@dataclass
class Settings:
    brightness: int = 0
    saturation: float = 1.0
    contrast: float = 1.0
    scale: float = 1.0
    paused: bool = False
    show_help: bool = False
