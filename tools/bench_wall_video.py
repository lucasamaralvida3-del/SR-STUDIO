#!/usr/bin/env python3
"""Mede onde vai o tempo da gravação do painel: preparar, desenhar, converter a cor e comprimir."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def flyer(products: int = 11):
    from srstudio.graphics2 import product_bank
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    rows = []
    for name in names[:: max(1, len(names) // products)][:products]:
        found = product_bank.find_bank_photo(name)
        rows.append({"id": str(len(rows)), "code": f"E{len(rows)}", "name": name, "original_name": name, "price": 5 + len(rows) * 1.37,
                     "unit": ("KG", "UN")[len(rows) % 2], "image_path": str(found["path"]) if found else ""})
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = rows
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "santa-juliana",
                                                      "date": "17/12/2026", "model": "grade"})
    assert result.ok, result.message
    return session.document


def main() -> int:
    home = tempfile.mkdtemp(prefix="sr-bench-")
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = home
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication(["bench"])
    import av

    from srstudio.graphics2 import wall_video as v
    from srstudio.graphics2.tv_motion import Stage
    print("núcleos", os.cpu_count(), "av", av.__version__, av.library_versions.get("libavcodec"))
    print("codificadores", [name for name in sorted(av.codecs_available) if name.startswith(("h264_", "libx264"))])
    document = flyer()
    started = time.perf_counter()
    program = v.make_program(document, Stage(v.SIZE), Path(home), walls=v.plan_walls(document)[:1])
    for segment in program.segments:
        program.frame(segment.start + segment.frames // 2)
    print("preparar", round(time.perf_counter() - started, 1), "s; quadros", program.total)
    numbers = list(range(0, min(program.total, 360), 3))
    started = time.perf_counter()
    images = [program.frame(n) for n in numbers[:60]]
    print("desenhar 1 linha", round(1000 * (time.perf_counter() - started) / 60), "ms")
    for workers in (2, 4):
        started = time.perf_counter()
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(program.frame, numbers[60:120]))
        print("desenhar", workers, "linhas", round(1000 * (time.perf_counter() - started) / 60), "ms")

    def converted(image):
        return av.VideoFrame.from_image(image).reformat(format="yuv420p")
    started = time.perf_counter()
    frames = [converted(image) for image in images]
    print("converter 1 linha", round(1000 * (time.perf_counter() - started) / 60), "ms")
    started = time.perf_counter()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(converted, images))
    print("converter 4 linhas", round(1000 * (time.perf_counter() - started) / 60), "ms")
    for codec, options, threads in (("libx264", {"preset": "veryfast", "crf": "20", "profile": "high"}, "FRAME"),
                                    ("libx264", {"preset": "superfast", "crf": "20", "profile": "high"}, "FRAME"),
                                    ("libx264", {"preset": "ultrafast", "crf": "20"}, "FRAME"),
                                    ("h264_mf", {}, ""), ("h264_qsv", {}, ""), ("h264_nvenc", {}, ""), ("h264_amf", {}, "")):
        target = Path(home) / "teste.mp4"
        try:
            with av.open(str(target), "w") as box:
                stream = box.add_stream(codec, rate=30)
                stream.width, stream.height, stream.pix_fmt, stream.options = *v.SIZE, "yuv420p", options
                if threads:
                    stream.thread_type = threads
                started = time.perf_counter()
                for index, frame in enumerate(frames * 2):
                    frame.pts = index
                    for packet in stream.encode(frame):
                        box.mux(packet)
                for packet in stream.encode():
                    box.mux(packet)
            print(codec, options.get("preset", ""), round(1000 * (time.perf_counter() - started) / 120), "ms;", round(target.stat().st_size / 1e6, 1), "MB")
        except Exception as exc:  # noqa: BLE001 - só informa
            print(codec, "não:", str(exc)[:90])
    import cProfile
    import pstats

    from srstudio.graphics2 import video_export as ve
    normal = ve.drawn_together
    for workers in (1, 2, 3, 4, 6):
        v.drawn_together = lambda total, draw, same=None, w=workers: normal(total, draw, same, w)
        started = time.perf_counter()
        _path, seconds = v.export_wall_video(document, Path(home) / "painel.mp4")
        print("gravação inteira", workers, "linhas", round(time.perf_counter() - started, 1), "s para", round(seconds, 1), "s de vídeo;", round(_path.stat().st_size / 1e6, 1), "MB")

    v.drawn_together = normal
    started = time.perf_counter()
    _path, seconds = v.export_wall_video(document, Path(home) / "painel.mp4", detail=True)
    print("gravação inteira com detalhe", round(time.perf_counter() - started, 1), "s; ", round(_path.stat().st_size / 1e6, 1), "MB")

    class Nothing:
        """Só desenha e converte: mostra quanto o x264 disputa o processador."""

        def __init__(self, path, size):
            path.write_bytes(b"x")

        def prepare(self, image):
            return av.VideoFrame.from_image(image).reformat(format="yuv420p")

        def write(self, image):
            pass

        def close(self):
            pass

        abort = close
    v.drawn_together = lambda total, draw, same=None: normal(total, draw, same, 4)
    started = time.perf_counter()
    v.export_wall_video(document, Path(home) / "nada.mp4", writer=Nothing)
    print("sem comprimir, 4 linhas", round(time.perf_counter() - started, 1), "s")
    profile = cProfile.Profile()
    profile.enable()
    for n in range(0, program.total, 8):
        program.frame(n)
    profile.disable()
    pstats.Stats(profile).sort_stats("tottime").print_stats(10)
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
