"""Microfone: quanto barulho está sendo feito agora."""


class MicMixin:
    """Nível de som do microfone (GPIO28); a thread leitora grava ``_mic_raw``."""

    def _init_mic(self):
        self._mic_raw = 0

    def get_mic_raw(self):
        # type: () -> int
        """Pico de amplitude cru do último relatório (0-65535), para calibrar ``mic_scale``."""
        with self._state_lock:
            return self._mic_raw

    def get_mic_level(self):
        # type: () -> float
        """Nível de som de 0.0 (silêncio) a 1.0 (bem alto)."""
        return min(1.0, self.get_mic_raw() / self.mic_scale)

    def is_loud(self, threshold=0.5):
        # type: (float) -> bool
        """True enquanto o nível estiver em `threshold` ou acima (grito, palma, sopro)."""
        return self.get_mic_level() >= threshold
