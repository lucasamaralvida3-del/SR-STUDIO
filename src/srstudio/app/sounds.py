"""O som das notificações (Beta 1.20).

São dois ou três toques curtos, feitos pelo próprio programa: nada de arquivo de som de terceiros, e o volume
escolhido em Configurações vale só para o SR Studio.
"""
from __future__ import annotations

import io
import math
import sys
import time
import wave
from array import array
from pathlib import Path

RATE = 22050
VOLUMES = {"off": 0.0, "low": .10, "normal": .24, "high": .48}
LABELS = {"off": "Desligado", "low": "Baixo", "normal": "Normal", "high": "Alto"}
# (frequência em Hz, começo em s, duração em s) de cada toque
MELODIES = {
    "good": ((784.0, 0.0, .16), (1046.5, .09, .30)),
    "alert": ((587.3, 0.0, .18), (440.0, .13, .34)),
    "request": ((880.0, 0.0, .14), (1108.7, .10, .14), (1318.5, .20, .34)),
}
OF_TONE = {"danger": "alert", "warning": "alert", "request": "request"}
_GAP = .9  # vários avisos juntos tocam uma vez só


def melody_of(tone: str) -> str:
    return OF_TONE.get(tone, "good")


def tune(melody: str, volume: float) -> bytes:
    """O arquivo WAV pronto, de 16 bits. Cada toque começa e termina em zero, sem estalo."""
    notes = MELODIES[melody]
    total = max(start + length for _hz, start, length in notes) + .02
    samples = [0.0] * int(total * RATE)
    for hz, start, length in notes:
        first, count = int(start * RATE), int(length * RATE)
        for index in range(count):
            at = index / RATE
            shape = min(1.0, at / .008) * math.exp(-at * 9) * min(1.0, (count - index) / (.02 * RATE))
            samples[first + index] += shape * (math.sin(2 * math.pi * hz * at) + .22 * math.sin(4 * math.pi * hz * at))
    peak = max(abs(value) for value in samples) or 1.0
    data = array("h", (int(value / peak * volume * 32000) for value in samples))
    if sys.byteorder == "big":
        data.byteswap()
    output = io.BytesIO()
    with wave.open(output, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(data.tobytes())
    return output.getvalue()


def _play_file(path: Path) -> bool:
    if sys.platform != "win32":
        return False
    import winsound
    try:
        # Sem esperar e sem o "ding" do Windows quando não há caixa de som.
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except RuntimeError:
        return False


class Sounder:
    def __init__(self, folder: Path | None = None, level: str = "normal", play=_play_file, clock=time.monotonic) -> None:
        self.folder = Path(folder) if folder is not None else None
        self.level = level
        self._play, self._clock = play, clock
        self._last = -10.0

    def ring(self, tone: str = "info", *, now: bool = False) -> bool:
        """Toca o som do aviso. ``now`` é o botão Ouvir de Configurações: toca mesmo se acabou de tocar."""
        volume = VOLUMES.get(self.level, VOLUMES["normal"])
        if not volume or self.folder is None:
            return False
        at = self._clock()
        if not now and at - self._last < _GAP:
            return False
        melody = melody_of(tone)
        path = self.folder / f"{melody}-{self.level if self.level in VOLUMES else 'normal'}-1.wav"
        try:
            if not path.is_file():
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = path.with_suffix(".tmp")
                temporary.write_bytes(tune(melody, volume))
                temporary.replace(path)
            played = self._play(path)
        except OSError:
            return False  # sem som o aviso continua aparecendo
        self._last = at
        return bool(played)


__all__ = ["LABELS", "MELODIES", "Sounder", "VOLUMES", "melody_of", "tune"]
