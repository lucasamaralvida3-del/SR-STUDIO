import sys, time, os, inspect
from concurrent.futures import ThreadPoolExecutor
import av, numpy as np
from PIL import Image
print("av", av.__version__, "np", np.__version__, "pil", Image.__version__, os.name)
im = Image.linear_gradient("L").resize((3840, 1080)).convert("RGB")
def t(name, f, n=30, w=1):
    f(); a = time.perf_counter()
    if w == 1:
        for _ in range(n): f()
    else:
        with ThreadPoolExecutor(w) as p: list(p.map(lambda _: f(), range(n)))
    print(f"{name:34s} x{w} {1000*(time.perf_counter()-a)/n:6.1f} ms")
fr = av.VideoFrame.from_image(im); half = fr.reformat(format="yuv422p"); light = half.planes[0]
raw = im.tobytes(); made = av.VideoFrame(3840, 2160, "yuv420p")
buf = np.empty((1080, 3840, 3), np.uint8)
def into():
    f = av.VideoFrame(3840, 1080, "rgb24"); np.asarray(f.planes[0])[:] = np.frombuffer(im.tobytes(), np.uint8) if f.planes[0].line_size == 11520 else 0
def double_np():
    m = av.VideoFrame(3840, 2160, "yuv420p"); dst = np.frombuffer(m.planes[0], np.uint8).reshape(2160, -1); src = np.frombuffer(light, np.uint8).reshape(-1, light.line_size)[:1080]
    dst[0::2, :3840] = src[:, :3840]; dst[1::2, :3840] = src[:, :3840]
    for a, b in zip(half.planes[1:], m.planes[1:]): np.frombuffer(b, np.uint8)[:] = np.frombuffer(a, np.uint8)[: b.buffer_size]
def scale(): fr.reformat(width=3840, height=2160, format="yuv420p", interpolation="POINT")
def scale_b(): fr.reformat(width=3840, height=2160, format="yuv420p", interpolation="FAST_BILINEAR")
def pil_double(): Image.frombuffer("L", (light.line_size, 1080), bytes(light)[: light.line_size * 1080], "raw", "L", 0, 1).resize((light.line_size, 2160), Image.Resampling.NEAREST).tobytes()
import ctypes
def address(obj):
    return ctypes.addressof((ctypes.c_char * len(obj)).from_buffer(obj)) if not isinstance(obj, bytes) else obj
def double_c():
    m = av.VideoFrame(3840, 2160, "yuv420p"); line = light.line_size
    src = m0 = memoryview(light); dst = memoryview(m.planes[0])
    a = ctypes.addressof(ctypes.c_char.from_buffer(src)); b = ctypes.addressof(ctypes.c_char.from_buffer(dst))
    for y in range(1080):
        ctypes.memmove(b + 2 * y * line, a + y * line, line); ctypes.memmove(b + (2 * y + 1) * line, a + y * line, line)
full = im.resize((3840, 2160), Image.Resampling.NEAREST)
for w in (1, 4):
    t("copy rgb", lambda: im.copy(), w=w)
    t("tobytes", lambda: im.tobytes(), w=w)
    t("from_image", lambda: av.VideoFrame.from_image(im), w=w)
    t("reformat 422", lambda: fr.reformat(format="yuv422p"), w=w)
    t("reformat 420 POINT x2", scale, w=w)
    t("reformat 420 FASTBIL x2", scale_b, w=w)
    t("bytes(plane)", lambda: bytes(light), w=w)
    t("pil dobra", pil_double, w=w)
    t("novo quadro", lambda: av.VideoFrame(3840, 2160, "yuv420p"), w=w)
    t("update", lambda: made.planes[0].update(bytes(made.planes[0])), w=w)
    try: t("numpy dobra", double_np, w=w)
    except Exception as e: print("numpy dobra", e)
    try: t("ctypes dobra", double_c, w=w)
    except Exception as e: print("ctypes dobra", e)
    t("inteiro from_image+420", lambda: av.VideoFrame.from_image(full).reformat(format="yuv420p"), n=15, w=w)
    t("pil resize rgb", lambda: im.resize((1900, 900), Image.Resampling.BILINEAR), w=w)
    t("pil point", lambda: im.point([v // 2 for v in range(256)] * 3), w=w)
print(inspect.signature(av.VideoFrame.reformat) if hasattr(av.VideoFrame.reformat, "__signature__") else av.VideoFrame.reformat.__doc__)
