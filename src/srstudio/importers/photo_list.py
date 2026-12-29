"""A lista de produtos tirada de fotos (Beta 2.0).

Código de barras é lido neste PC, sem internet. Letra de mão e texto impresso vão para o Gemini, se a pessoa pôs a chave gratuita dela em
``leitor.json``; sem a chave, o texto impresso é lido pelo próprio Windows. O que sai daqui é só texto: quem confere é a pessoa.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image, ImageOps, UnidentifiedImageError

GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MODELS = ("gemini-3.1-flash-lite", "gemini-2.5-flash-lite")  # nível gratuito; o segundo entra se o primeiro sair do ar
PHOTOS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
ASK = """Esta foto é de um supermercado brasileiro: uma lista de produtos escrita à mão ou impressa, ou a embalagem de um produto.
Copie os produtos na ordem em que aparecem, um por item, com marca e peso. Complete as abreviações só quando tiver certeza
(sh. = shampoo, sab. = sabonete, desod = desodorante, marg = margarina, det. = detergente, mac. = macarrão, vd = vidro ou verde).
Um triângulo depois do nome é a marca Delta. Não invente produto, marca nem peso: na dúvida, copie como está escrito e ponha duvida=true.
Item riscado: riscado=true. Data ou título no topo vai em titulo, e não na lista. Ignore o que aparece do outro lado do papel e a marca d'água da câmera."""
SCHEMA = {"type": "OBJECT", "required": ["titulo", "itens"], "properties": {
    "titulo": {"type": "STRING"},
    "itens": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["texto", "riscado", "duvida"], "properties": {
        "texto": {"type": "STRING"}, "riscado": {"type": "BOOLEAN"}, "duvida": {"type": "BOOLEAN"}}}}}}
# O leitor de texto que já vem no Windows 10 e 11.
_WINDOWS_OCR = r"""
param([string]$Path)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$task = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait($operation, $type) { $run = $task.MakeGenericMethod($type).Invoke($null, @($operation)); $run.Wait(); $run.Result }
$file = Wait ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
$stream = Wait ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Wait ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Wait ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { exit 3 }
$result = Wait ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
foreach ($line in $result.Lines) { [Console]::Out.WriteLine($line.Text) }
"""


class ReaderError(RuntimeError):
    """Não deu para ler. A mensagem já é para a pessoa."""


@dataclass(slots=True)
class Reading:
    title: str = ""
    items: list[str] = field(default_factory=list)
    doubts: list[str] = field(default_factory=list)
    crossed: list[str] = field(default_factory=list)
    by: str = ""  # "barras", "gemini" ou "windows"


class ReaderKey:
    """A chave do Gemini, só neste PC."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    @property
    def value(self) -> str:
        try:
            return str(json.loads(self.path.read_text(encoding="utf-8")).get("key") or "")
        except (OSError, ValueError, AttributeError):
            return ""

    def save(self, key: str) -> None:
        key = str(key or "").strip()
        if key and not re.fullmatch(r"[A-Za-z0-9_\-.]{20,200}", key):
            raise ValueError("Esta chave não parece do Google AI Studio. Copie de novo, inteira.")
        if not key:
            self.path.unlink(missing_ok=True)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"key": key}), encoding="utf-8")


def open_photo(source: str | Path | bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as raw:
            return ImageOps.exif_transpose(raw).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ReaderError("Não consegui abrir esta foto.") from exc


def barcodes(image: Image.Image) -> list[str]:
    """Os códigos de produto da foto, de cima para baixo."""
    try:
        import zxingcpp
    except ImportError:
        return []
    found: dict[str, int] = {}
    for size in (1600, 2600):  # foto de perto e foto com vários produtos
        view = image.copy()
        view.thumbnail((size, size))
        for code in zxingcpp.read_barcodes(view):
            text = str(code.text or "").strip()
            if re.fullmatch(r"\d{8}|\d{12,14}", text) and "QR" not in str(code.format):
                found.setdefault(text, round(code.position.top_left.y / view.height * 1000))
        if found:
            break
    return sorted(found, key=found.get)


def _jpeg(image: Image.Image, size: int = 1800) -> bytes:
    view = image.copy()
    view.thumbnail((size, size))
    buffer = io.BytesIO()
    view.save(buffer, "JPEG", quality=86)
    return buffer.getvalue()


def _gemini(image: Image.Image, key: str, *, post=urlopen) -> Reading:
    body = json.dumps({
        "contents": [{"parts": [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(_jpeg(image)).decode()}}, {"text": ASK}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": SCHEMA}}).encode()
    for number, model in enumerate(MODELS):
        request = Request(GEMINI.format(model=model), data=body, method="POST", headers={"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with post(request, timeout=90) as answer:
                data = json.loads(answer.read())
            break
        except HTTPError as exc:
            with exc:
                detail = exc.read(4000).decode("utf-8", "replace")
            if exc.code == 404 and number + 1 < len(MODELS):
                continue
            if exc.code in (401, 403) or "API_KEY" in detail or "API key" in detail:
                raise ReaderError("O Google não aceitou a chave do leitor de fotos. Confira a chave em Montador, Leitor de fotos.") from None
            if exc.code == 429:
                raise ReaderError("O limite gratuito do leitor de fotos acabou por agora. Espere um pouco, ou digite a lista.") from None
            raise ReaderError(f"O leitor de fotos do Google não respondeu ({exc.code}). Tente de novo, ou digite a lista.") from None
        except (URLError, OSError) as exc:
            raise ReaderError("Sem internet para ler a letra de mão. Digite ou cole a lista.") from exc
        except ValueError as exc:
            raise ReaderError("O leitor de fotos respondeu de um jeito diferente. Tente de novo, ou digite a lista.") from exc
    try:
        made = json.loads("".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"]))
        rows = [(" ".join(str(row["texto"]).split()), bool(row.get("riscado")), bool(row.get("duvida"))) for row in made["itens"]]
        title = " ".join(str(made.get("titulo") or "").split())
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ReaderError("O leitor de fotos não entendeu esta foto. Tire outra, mais de perto e sem sombra.") from exc
    return Reading(title, [text for text, crossed, _doubt in rows if text and not crossed], [text for text, crossed, doubt in rows if text and doubt and not crossed],
                   [text for text, crossed, _doubt in rows if text and crossed], "gemini")


def _windows(image: Image.Image) -> Reading:
    if os.name != "nt":
        raise ReaderError("Não achei código de barras nesta foto. Para letra de mão, ponha a chave gratuita do Google em Leitor de fotos.")
    with tempfile.TemporaryDirectory(prefix="srstudio-foto-") as folder:
        photo, script = Path(folder) / "foto.png", Path(folder) / "ler.ps1"
        view = image.copy()
        view.thumbnail((2400, 2400))
        view.save(photo)
        script.write_text(_WINDOWS_OCR, encoding="utf-8-sig")
        try:
            done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Path", str(photo)],
                                  capture_output=True, timeout=60, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ReaderError("O leitor de texto do Windows não respondeu. Digite ou cole a lista.") from exc
    lines = [" ".join(line.split()) for line in done.stdout.decode("utf-8", "replace").splitlines()]
    lines = [line for line in lines if len(line) > 2]
    if done.returncode or not lines:
        raise ReaderError("Não consegui ler esta foto. Para letra de mão, ponha a chave gratuita do Google em Leitor de fotos.")
    return Reading("", lines, list(lines), [], "windows")


def read_photo(source: str | Path | bytes, key: str = "") -> Reading:
    image = open_photo(source)
    if codes := barcodes(image):
        return Reading(items=codes, by="barras")
    return _gemini(image, key) if key else _windows(image)


__all__ = ["PHOTOS", "Reading", "ReaderError", "ReaderKey", "barcodes", "open_photo", "read_photo"]
