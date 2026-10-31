"""Short native CS cues over the existing device/focus/volume audio owner."""
from __future__ import annotations

import time

from PySide6.QtMultimedia import QSoundEffect

from .ui_audio import ReliableAudioPool


class Cs2CuePool(ReliableAudioPool):
    # Five source cards may sound together. Do not cut voice 1 on kill 3.
    # A cold load is not a replay queue: its newest request may wait 250ms,
    # then must be discarded rather than sounding after the visual impact.
    MAX_COLD_AGE = .25

    def __init__(self, root):
        self._queued_at = {}
        super().__init__(root, voices_per_sound=5, fallback_voices=5)

    def play(self, name, volume):
        self._pending.pop(name, None)
        self._queued_at[name] = time.perf_counter()
        return super().play(name, volume)

    def _on_status(self, name, voice, status):
        if status in (QSoundEffect.Status.Ready, QSoundEffect.Status.Error):
            started = self._queued_at.pop(name, None)
            if started is not None and time.perf_counter()-started > self.MAX_COLD_AGE:
                self._pending.pop(name, None)
        super()._on_status(name, voice, status)

    def stop(self):
        self._queued_at.clear()
        super().stop()
