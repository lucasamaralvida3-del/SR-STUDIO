"""Baixa os dois modelos que reconhecem o produto na foto e guarda os pesos na metade do tamanho.

Vêm da versão publicada do projeto rembg e são conferidos pelo SHA-256. Os pesos passam de 32 para 16 bits, e um Cast no
começo do modelo os devolve a 32 bits quando ele é aberto: o arquivo cai pela metade e a conta continua a mesma.
Não usa nenhuma biblioteca além do numpy, para o resultado ser sempre idêntico.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "src" / "srstudio" / "graphics2" / "native"
ORIGIN = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/"
# nome no programa: (arquivo de origem, SHA-256 da origem, SHA-256 do resultado)
MODELS = {
    "recorte-borda.onnx": ("isnet-general-use.onnx", "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a", "7fb62938dd3ebdbe24e5b09d6bd02ef45bcbc1e47ca5c02d76666aa7b36d739d"),
    "recorte-forma.onnx": ("silueta.onnx", "75da6c8d2f8096ec743d071951be73b4a8bc7b3e51d9a6625d63644f90ffeedb", "75da6c8d2f8096ec743d071951be73b4a8bc7b3e51d9a6625d63644f90ffeedb"),
}
FLOAT, HALF = 1, 10


# ---- O formato do arquivo (protobuf) ------------------------------------------------------------------
def _varint(value: int) -> bytes:
    out = bytearray()
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    out.append(value)
    return bytes(out)


def _read_varint(data, at: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[at]
        value |= (byte & 127) << shift
        at, shift = at + 1, shift + 7
        if byte < 128:
            return value, at


def _fields(data):
    """(número, tipo, valor) de cada campo, na ordem."""
    at = 0
    while at < len(data):
        key, at = _read_varint(data, at)
        kind = key & 7
        if kind == 0:
            value, at = _read_varint(data, at)
        elif kind == 2:
            size, at = _read_varint(data, at)
            value, at = data[at:at + size], at + size
        else:
            size = 8 if kind == 1 else 4
            value, at = data[at:at + size], at + size
        yield key >> 3, kind, value


def _field(number: int, kind: int, value) -> bytes:
    head = _varint(number << 3 | kind)
    if kind == 0:
        return head + _varint(value)
    return head + (_varint(len(value)) if kind == 2 else b"") + bytes(value)


def _name(message, number: int) -> bytes:
    return next((bytes(value) for key, kind, value in _fields(message) if key == number and kind == 2), b"")


def _cast(source: bytes, target: bytes) -> bytes:
    attribute = _field(1, 2, b"to") + _field(3, 0, FLOAT) + _field(20, 0, 2)
    return _field(1, 2, source) + _field(2, 2, target) + _field(4, 2, b"Cast") + _field(5, 2, attribute)


def _halve(tensor) -> tuple[bytes, bytes] | None:
    """(tensor em 16 bits, Cast que o devolve), ou None se não for um peso que valha a pena."""
    items = list(_fields(tensor))
    kind = next((value for key, _kind, value in items if key == 2), 0)
    raw = next((value for key, _kind, value in items if key == 9), None)
    if kind != FLOAT or raw is None or len(raw) < 4096:
        return None
    values = np.frombuffer(raw, "<f4")
    if np.abs(values).max(initial=0) > 65000:
        return None
    name = _name(tensor, 8)
    short = name + b".h"
    out = b"".join(_field(key, form, HALF if key == 2 else short if key == 8 else values.astype("<f2").tobytes() if key == 9 else value)
                   for key, form, value in items)
    return out, _cast(short, name)


def shrink(model: bytes) -> bytes:
    done = []
    for key, kind, value in _fields(memoryview(model)):
        if key != 7:
            done.append(_field(key, kind, value))
            continue
        casts, rest, renamed = [], [], set()
        graph = list(_fields(value))
        for number, form, item in graph:
            made = _halve(item) if number == 5 else None
            if made:
                renamed.add(_name(item, 8))
                casts.append(_field(1, 2, made[1]))
                rest.append((number, form, made[0]))
            else:
                rest.append((number, form, item))
        # Modelos antigos repetem os pesos na lista de entradas; quem virou Cast não pode mais estar nela.
        kept = [_field(number, form, item) for number, form, item in rest if not (number == 11 and _name(item, 1) in renamed)]
        done.append(_field(7, 2, b"".join(casts + kept)))
    return b"".join(done)


# ---- Baixar e conferir -------------------------------------------------------------------------------------
def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", type=Path, default=TARGET)
    parser.add_argument("--source", type=Path, help="pasta com os arquivos de origem já baixados")
    args = parser.parse_args()
    args.target.mkdir(parents=True, exist_ok=True)
    for name, (origin, before, after) in MODELS.items():
        target = args.target / name
        if after and target.is_file() and digest(target.read_bytes()) == after:
            print(f"{name}: já estava pronto")
            continue
        if args.source:
            data = (args.source / origin).read_bytes()
        else:
            with urllib.request.urlopen(ORIGIN + origin, timeout=300) as response:
                data = response.read()
        if digest(data) != before:
            raise SystemExit(f"{origin}: o arquivo baixado não é o esperado.")
        made = shrink(data)
        if after and digest(made) != after:
            raise SystemExit(f"{name}: o resultado não é o esperado ({digest(made)}).")
        partial = target.with_suffix(".parte")
        partial.write_bytes(made)
        partial.replace(target)
        print(f"{name}: {len(data) / 1e6:.1f} MB -> {len(made) / 1e6:.1f} MB  {digest(made)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
