import sys
import time
import shutil
import signal
import argparse
import cv2
import numpy as np
import config
from ansi import Ansi
from settings import Settings
from terminal import Terminal

# delete
COLOR_CODES = {ch: f"\033[38;2;{{r}};{{g}};{{b}}m{ch}{Ansi.RESET}" for ch in config.CHARS}


def get_term_size():
    return shutil.get_terminal_size(config.DEFAULT_TERM_SIZE)


def scale_frame(frame, terminal_width, terminal_height, settings):
    height, width = frame.shape[:2]
    
    rows = max(1, int((terminal_height - \
                       config.TERM_MARGIN_ROWS) * settings.scale))
    cols = max(1, int((terminal_width - \
                       config.TERM_MARGIN_COLS) * settings.scale))
    
    aspect = width / height
    
    new_cols = min(cols, int(rows * aspect * config.CHAR_ASPECT))
    new_rows = min(rows, int(new_cols / (aspect * config.CHAR_ASPECT)))
    
    new_cols = max(1, new_cols)
    new_rows = max(1, new_rows)
    
    return cv2.resize(frame, (new_cols, new_rows), 
                      interpolation=cv2.INTER_LINEAR)


def adjust_frame(small, settings):
    frame = small.astype(np.float32)

    if settings.contrast != 1.0:
        frame = (frame - 128.0) * settings.contrast + 128.0

    if settings.brightness != 0:
        frame = frame + settings.brightness

    if settings.saturation != 1.0:
        b = frame[..., 0]
        g = frame[..., 1]
        r = frame[..., 2]

        gray = config.LUMA_R * r + config.LUMA_G * g + config.LUMA_B * b
        frame = gray[..., None] + \
            (frame - gray[..., None]) * settings.saturation

    np.clip(frame, 0, config.MAX_CHANNEL_VALUE, out=frame)

    return frame.astype(np.uint8)


def frame_to_ascii(frame, terminal_width, terminal_height, settings):
    small = scale_frame(frame, terminal_width, terminal_height, settings)
    small = adjust_frame(small, settings)
    
    out_lines = []
    
    for y in range(small.shape[0]):
        line_chars = []
    
        for x in range(small.shape[1]):
            b, g, r = small[y, x]
            gray = config.LUMA_R * r + config.LUMA_G * g + config.LUMA_B * b
    
            idx = int(gray / config.MAX_CHANNEL_VALUE * (len(config.CHARS) - 1))
            c = config.CHARS[idx]
            line_chars.append(COLOR_CODES[c].format(r=r, g=g, b=b))
        out_lines.append("".join(line_chars) + Ansi.CLEAR_LINE)
    return "\n".join(out_lines)


def status_bar(settings):
    state = "PAUSED | " if settings.paused else ""
    info = (
        f"{state}bright {settings.brightness:+d} | "
        f"sat {settings.saturation:.2f} | "
        f"contrast {settings.contrast:.2f} | "
        f"scale {settings.scale:.2f}"
    )
    return info + f"  [{config.KEY_HELP}] help [{config.KEY_QUIT}] quit"


def help_text():
    return "\n".join(
        [
            "Controls:",
            f"  {config.KEY_BRIGHT_DOWN}/{config.KEY_BRIGHT_UP}   brightness -/+{config.SETTING_STEP_BRIGHTNESS}",
            f"  {config.KEY_SAT_DOWN}/{config.KEY_SAT_UP}     saturation -/+{config.SETTING_STEP_SATURATION}",
            f"  {config.KEY_CONTRAST_DOWN}/{config.KEY_CONTRAST_UP} contrast -/+{config.SETTING_STEP_CONTRAST}",
            f"  {config.KEY_SCALE_DOWN}/{config.KEY_SCALE_UP}   size -/+{config.SETTING_STEP_SCALE}",
            f"  {config.KEY_PAUSE}          pause/play (video)",
            f"  {config.KEY_HELP}           show/hide help",
            f"  {config.KEY_QUIT} / Esc      quit",
        ]
    )


def apply_key(key, settings):
    match key:
        case config.KEY_QUIT | "\x1b":
            return False
        case config.KEY_HELP:
            settings.show_help = not settings.show_help
        case config.KEY_PAUSE:
            settings.paused = not settings.paused
        case config.KEY_BRIGHT_UP:
            settings.brightness = min(
                int(config.MAX_CHANNEL_VALUE),
                settings.brightness + config.SETTING_STEP_BRIGHTNESS,
            )
        case config.KEY_BRIGHT_DOWN:
            settings.brightness = max(
                -int(config.MAX_CHANNEL_VALUE),
                settings.brightness - config.SETTING_STEP_BRIGHTNESS,
            )
        case config.KEY_SAT_UP:
            settings.saturation = min(
                config.SETTING_MAX,
                round(settings.saturation + config.SETTING_STEP_SATURATION, 2),
            )
        case config.KEY_SAT_DOWN:
            settings.saturation = max(
                config.SETTING_MIN,
                round(settings.saturation - config.SETTING_STEP_SATURATION, 2),
            )
        case config.KEY_CONTRAST_UP:
            settings.contrast = min(
                config.SETTING_MAX,
                round(settings.contrast + config.SETTING_STEP_CONTRAST, 2),
            )
        case config.KEY_CONTRAST_DOWN:
            settings.contrast = max(
                config.SETTING_MIN,
                round(settings.contrast - config.SETTING_STEP_CONTRAST, 2),
            )
        case config.KEY_SCALE_UP:
            settings.scale = min(
                config.SETTING_MAX_SCALE,
                round(settings.scale + config.SETTING_STEP_SCALE, 2),
            )
        case config.KEY_SCALE_DOWN:
            settings.scale = max(
                config.SETTING_MIN_SCALE,
                round(settings.scale - config.SETTING_STEP_SCALE, 2),
            )
    return True


def compose_output(art, settings):
    out = Ansi.HOME + art
    if settings.show_help:
        out += "\n" + help_text()
    out += "\n" + status_bar(settings) + Ansi.CLEAR_TO_END
    return out


def show_image(path, term):
    img = cv2.imread(path)
    if img is None:
        print(f"Error: cannot open {path}")
        sys.exit(1)

    settings = Settings()
    running = True
    while running:
        terminal_width, terminal_height = get_term_size()
        art = frame_to_ascii(img, terminal_width, terminal_height, settings)
        print(compose_output(art, settings), end="", flush=True)

        if not term.is_tty:
            break

        key = term.get_key(timeout=0.2)
        while key is not None:
            if key in ("\r", "\n", config.KEY_QUIT, "\x1b"):
                running = False
                break
            if not apply_key(key, settings):
                running = False
                break
            key = term.get_key(0)


def play_video(path, term):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        print(f"Error: cannot open {path}")
        sys.exit(1)

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        fps = config.DEFAULT_FPS
    frame_delay = 1.0 / fps

    settings = Settings()
    frame = None
    running = True

    def cleanup(*_):
        cap.release()
        term.restore()
        print(Ansi.SHOW_CURSOR, end="", flush=True)
        sys.exit(0)

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    try:
        while running:
            if not settings.paused:
                ret, frame = cap.read()
                if not ret:
                    break
                key = term.get_key(timeout=frame_delay)
            else:
                key = term.get_key(timeout=0.05)

            while key is not None:
                if not apply_key(key, settings):
                    running = False
                    break
                key = term.get_key(0)

            if frame is not None and running:
                terminal_width, terminal_height = get_term_size()
                art = frame_to_ascii(frame, terminal_width, terminal_height, settings)
                print(compose_output(art, settings), end="", flush=True)
    finally:
        cap.release()
        print(Ansi.SHOW_CURSOR, end="", flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Play video or show image as colored ASCII art in the terminal.",
        epilog=(
            "Controls while running:\n"
            "  b/B  brightness down/up\n"
            "  s/S  saturation down/up\n"
            "  c/C  contrast down/up\n"
            "  z/Z  size down/up\n"
            "  Space  pause/play (video)\n"
            "  h  show/hide help\n"
            "  q or Esc  quit"
        ),
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--video", metavar="PATH", help="path to a video file to play")
    group.add_argument("--image", metavar="PATH", help="path to an image file to show")
    args = parser.parse_args()

    with Terminal() as term:
        print(Ansi.HIDE_CURSOR + Ansi.CLEAR + Ansi.HOME, end="", flush=True)
        try:
            if args.image:
                show_image(args.image, term)
            elif args.video:
                play_video(args.video, term)
        finally:
            print(Ansi.SHOW_CURSOR, end="", flush=True)


if __name__ == "__main__":
    main()
