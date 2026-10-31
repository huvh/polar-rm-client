"""Offline conversion of the pinned ASCII artwork; never run upstream scripts.

Requires an explicit local source checkout, font and FFmpeg. The client only
plays the generated MP4; no converter, source checkout or network is needed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

SOURCE_URL = "https://github.com/Chion82/ASCII_bad_apple"
SOURCE_COMMIT = "e15402689a94cb6d3ea08b56bff535e14beae47a"
SOURCE_SHA256 = "c1f5c8440736070454575090a38335e3c00def0aa0eed92b9bba4cde0528246f"
WIDTH, HEIGHT, FPS = 1280, 720, 10
COLS, ROWS, CELL_W, CELL_H = 100, 30, 10, 20


def source_frames(path: Path) -> list[bytes]:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("play.txt does not match the reviewed upstream commit")
    # run.py replaces periods with spaces and advances at floor(elapsed * 10).
    frames = raw.replace(b".", b" ").split(b"SPLIT")
    if len(frames) != 2181 or any(
        len(rows := frame.splitlines()) != ROWS or any(len(row) != COLS for row in rows)
        for frame in frames
    ):
        raise ValueError("Unexpected ASCII frame geometry")
    return [b"".join(frame.splitlines()) for frame in frames]


def build(source: Path, font_path: Path, ffmpeg: Path, out: Path) -> dict:
    import numpy as np
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QImage, QPainter

    frames = source_frames(source / "play.txt")
    app = QGuiApplication.instance() or QGuiApplication([])
    font_id = QFontDatabase.addApplicationFont(str(font_path))
    families = QFontDatabase.applicationFontFamilies(font_id)
    if not families:
        raise ValueError("Cannot load the supplied font")
    font = QFont(families[0]); font.setPixelSize(18)
    font.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    metrics = QFontMetricsF(font)
    baseline = (CELL_H - metrics.height()) / 2 + metrics.ascent()
    atlas = np.zeros((256, CELL_H, CELL_W), dtype=np.uint8)
    for char in set(b"".join(frames)):
        glyph = QImage(CELL_W, CELL_H, QImage.Format_RGB32); glyph.fill(0)
        painter = QPainter(glyph)
        try:
            painter.setFont(font); painter.setPen(0xffffffff)
            painter.drawText(QPointF((CELL_W - metrics.horizontalAdvance(chr(char))) / 2, baseline), chr(char))
        finally:
            painter.end()
        glyph = glyph.convertToFormat(QImage.Format_Grayscale8)
        atlas[char] = np.frombuffer(glyph.bits(), dtype=np.uint8).reshape(CELL_H, glyph.bytesPerLine())[:, :CELL_W]
    canvas = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
    left, top = (WIDTH - COLS * CELL_W) // 2, (HEIGHT - ROWS * CELL_H) // 2

    def raster(data):
        codes = np.frombuffer(data, dtype=np.uint8).reshape(ROWS, COLS)
        grid = atlas[codes].transpose(0, 2, 1, 3).reshape(ROWS * CELL_H, COLS * CELL_W)
        canvas[top:top + grid.shape[0], left:left + grid.shape[1]] = grid
        return canvas

    out.mkdir(parents=True, exist_ok=True)
    temporary = out / "ascii-bad-apple.part.mp4"
    destination = out / "ascii-bad-apple.mp4"
    command = [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y",
               "-f", "rawvideo", "-pixel_format", "gray", "-video_size", f"{WIDTH}x{HEIGHT}",
               "-framerate", str(FPS), "-i", "pipe:0", "-an", "-c:v", "libx264",
               "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(temporary)]
    # Conversion is explicitly offline and blocking, never called by the UI.
    with (out / "ascii-bad-apple.build.log").open("wb") as diagnostics:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                   stderr=diagnostics,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for data in frames:
                process.stdin.write(raster(data).tobytes())
            process.stdin.close()
            if process.wait() != 0:
                raise RuntimeError("FFmpeg failed; see ascii-bad-apple.build.log")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    temporary.replace(destination)
    poster = out / "ascii-bad-apple.png"
    pixels = raster(frames[640])
    if not QImage(pixels.data, WIDTH, HEIGHT, pixels.strides[0], QImage.Format_Grayscale8).save(str(poster)):
        raise RuntimeError("Cannot save the wallpaper poster")
    version = subprocess.check_output([str(ffmpeg), "-version"], text=True,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).splitlines()[0]
    manifest = {
        "source_url": SOURCE_URL, "source_commit": SOURCE_COMMIT,
        "source_file": "play.txt", "source_sha256": SOURCE_SHA256,
        "adaptation": "Exact ASCII frames, periods replaced with spaces; offline glyph rasterization. No audio.",
        "frame_count": len(frames), "fps": FPS, "duration_seconds": len(frames) / FPS,
        "grid": [COLS, ROWS], "cell_pixels": [CELL_W, CELL_H], "size": [WIDTH, HEIGHT],
        "font": {"name": font_path.name, "sha256": hashlib.sha256(font_path.read_bytes()).hexdigest(),
                 "pixel_size": 18, "embedded": False},
        "ffmpeg_version": version,
        "license": "No LICENSE file supplied by upstream at the pinned commit; no redistribution permission inferred.",
        "assets": {path.name: {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                               "bytes": path.stat().st_size} for path in (destination, poster)},
    }
    (out / "ascii-bad-apple.manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--font", required=True, type=Path)
    parser.add_argument("--ffmpeg", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()
    result = build(args.source_dir, args.font, args.ffmpeg, args.out_dir)
    print(json.dumps({"frames": result["frame_count"], "assets": result["assets"]}))
