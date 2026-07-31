from enum import Enum


class Ansi(str, Enum):
    RESET = "\033[0m"
    HIDE_CURSOR = "\033[?25l"
    SHOW_CURSOR = "\033[?25h"
    CLEAR = "\033[2J"
    HOME = "\033[H"
    CLEAR_LINE = "\033[K"
    CLEAR_TO_END = "\033[J"
    BOLD = "\033[1m"
    DIM = "\033[2m"

    def __str__(self):
        return self.value
