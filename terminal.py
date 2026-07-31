import sys
import select
import termios
import tty


class Terminal:
    def __init__(self):
        self.fd = sys.stdin.fileno()
        self.old_attrs = None
        self.is_tty = sys.stdin.isatty()

    def __enter__(self):
        if self.is_tty:
            self.old_attrs = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)
        return self

    def __exit__(self, *exc):
        self.restore()

    def restore(self):
        if self.is_tty and self.old_attrs is not None:
            try:
                termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old_attrs)
            except termios.error:
                pass
            self.old_attrs = None

    def get_key(self, timeout=0.0):
        if not self.is_tty:
            return None
        ready, _, _ = select.select([sys.stdin], [], [], timeout)
        if not ready:
            return None
        key = sys.stdin.read(1)
        if key == "\x1b":
            seq = key
            for _ in range(2):
                ready, _, _ = select.select([sys.stdin], [], [], 0.05)
                if not ready:
                    break
                seq += sys.stdin.read(1)
            return seq
        return key
