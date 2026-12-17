"""Gravação pela placa de vídeo, quando ela dá conta.

A placa só é usada depois de provar, num processo à parte, que grava no tamanho pedido e que a imagem
que sai é a mesma que entrou. Placa antiga, driver com defeito ou teste demorado: o vídeo é gravado
pelo processador, como sempre foi. Um defeito no driver derruba só o processo do teste.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

# Na ordem em que costumam ser mais rápidos. O último é o do próprio Windows.
CODECS: dict[str, dict[str, str]] = {
    "h264_nvenc": {"preset": "p4", "tune": "hq", "rc": "vbr", "cq": "21", "b:v": "0", "profile": "high"},
    "h264_qsv": {"preset": "faster", "global_quality": "21", "profile": "high"},
    "h264_amf": {"quality": "balanced", "rc": "cqp", "qp_i": "20", "qp_p": "21", "qp_b": "23", "profile": "high"},
    "h264_mf": {"hw_encoding": "1", "rate_control": "quality", "quality": "88"},
}
NAMES = {"h264_nvenc": "NVIDIA", "h264_qsv": "Intel", "h264_amf": "AMD", "h264_mf": "Windows"}
FLAG = "--video-probe"
WAIT = 25  # segundos: passou disso, não vale a pena
_found: dict[tuple[int, int], str] = {}


def _pattern(size: tuple[int, int], number: int):
    """Quadro de teste com degradê, blocos e um quadrado andando: erro de cor ou de ordem aparece."""
    from PIL import Image, ImageDraw
    image = Image.linear_gradient("L").resize(size).convert("RGB")
    pen = ImageDraw.Draw(image)
    w, h = size
    for place, color in enumerate(("#E3262E", "#0B3BD6", "#FFD23F", "#1B8A3A", "#FFFFFF", "#111111")):
        pen.rectangle((w * place // 6, h // 3, w * (place + 1) // 6, h // 2), fill=color)
    left = w * number // 12
    pen.rectangle((left, h * 2 // 3, left + w // 10, h * 5 // 6), fill="#FF8A1F")
    return image


def proves(codec: str, size: tuple[int, int], frames: int = 12) -> bool:
    """Grava alguns quadros com a placa, abre o arquivo e compara com o que foi mandado."""
    import av
    from PIL import ImageChops, ImageStat
    sent = [_pattern(size, number) for number in range(frames)]
    with tempfile.TemporaryDirectory(prefix="sr-placa-") as folder:
        target = Path(folder) / "teste.mp4"
        with av.open(str(target), "w", format="mp4") as box:
            stream = box.add_stream(codec, rate=30)
            stream.width, stream.height, stream.pix_fmt, stream.options = *size, "nv12", dict(CODECS[codec])
            for number, image in enumerate(sent):
                frame = av.VideoFrame.from_image(image).reformat(format="nv12")
                frame.pts = number
                box.mux(stream.encode(frame))
            box.mux(stream.encode())
        with av.open(str(target)) as box:
            got = [frame.to_image() for frame in box.decode(video=0)]
    if len(got) != frames or got[0].size != size:
        return False
    small = (320, 180)
    return all(max(ImageStat.Stat(ImageChops.difference(a.resize(small), b.resize(small))).mean) < 5 for a, b in zip(sent, got, strict=True))


def probe_main(arguments: list[str]) -> int:
    """Entrada do processo de teste: ``codec largura altura``. Zero é aprovado."""
    try:
        codec, width, height = arguments[0], int(arguments[1]), int(arguments[2])
        return 0 if codec in CODECS and proves(codec, (width, height)) else 3
    except Exception:  # noqa: BLE001 - qualquer falha quer dizer "use o processador"
        return 4


def _command(codec: str, size: tuple[int, int]) -> list[str]:
    start = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "srstudio.graphics2.entrypoint"]
    return [*start, FLAG, codec, str(size[0]), str(size[1])]


def _approved(codec: str, size: tuple[int, int]) -> bool:
    try:
        return subprocess.run(_command(codec, size), timeout=WAIT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def best_codec(size: tuple[int, int]) -> str:
    """O gravador da placa aprovado neste computador, ou vazio para usar o processador. Testa uma vez por sessão."""
    if os.environ.get("SR_STUDIO_VIDEO_CPU"):
        return ""
    if size not in _found:
        try:
            import av
            here = av.codecs_available
        except ImportError:
            return ""
        wanted = [codec for codec in CODECS if codec in here and not (codec == "h264_mf" and os.name != "nt")]
        _found[size] = next((codec for codec in wanted if _approved(codec, size)), "")
    return _found[size]


__all__ = ["CODECS", "FLAG", "NAMES", "best_codec", "probe_main", "proves"]
