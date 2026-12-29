"""Imprimir as plaquinhas direto na impressora do Windows (Beta 1.14).

- ``print_pdf``: desenha cada página do PDF na impressora, sem precisar de Acrobat ou outro leitor de PDF.
- ``choose_printer``: abre a janela de impressão do próprio Windows (impressora, cópias e o botão
  "Preferências", que é a configuração da impressora). A escolha fica guardada para o próximo "Imprimir".
- ``PrinterChoice``: impressora + configuração guardadas em ``impressao/impressora.json``.
- ``for_paper``: a impressora, o papel e a bandeja de cada folha (A4 e A5) da janela Imprimir (Beta 1.52).

Usa só o que já vem no Windows (``winspool``, ``gdi32``, ``comdlg32``) por ``ctypes`` e o ``pypdfium2``
que o SR Studio já traz.
"""
from __future__ import annotations

import base64
import json
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

# --------------------------------------------------------------------------
# Partes que não dependem do Windows (testadas em qualquer sistema)
# --------------------------------------------------------------------------
DM_COPIES = 0x00000100
_DM_SIZE_AT, _DM_EXTRA_AT, _DM_FIELDS_AT, _DM_COPIES_AT = 68, 70, 72, 86
MAX_RENDER_DPI = 300
DM_PAPERSIZE, DM_PAPERLENGTH, DM_PAPERWIDTH, DM_DEFAULTSOURCE, DM_FORMNAME = 0x2, 0x4, 0x8, 0x200, 0x10000
_DM_PAPER_AT, _DM_SOURCE_AT = 78, 88
PAPERS = {"A4": 9, "A5": 11}  # DMPAPER_A4 e DMPAPER_A5
_AUTO_BINS = (7, 15)  # "a impressora escolhe" e "pelo formulário"
_MULTI = re.compile(r"multi|m[uú]lti|by-?pass|\b(mp|mpt|mpf|mf)\b", re.IGNORECASE)
_HAND_FEED = re.compile(_MULTI.pattern + r"|manual|avuls|envelope", re.IGNORECASE)
_FIRST_TRAY = re.compile(r"(bandeja|gaveta|tray|cassett?e|drawer|cass?\.?)\s*(de papel\s*)?0?1\b|padr[aã]o|standard|main|principal", re.IGNORECASE)


class PrintingError(RuntimeError):
    """Erro com uma frase que dá para mostrar para quem está imprimindo."""


class PaperSetupNeeded(PrintingError):
    """Falta a pessoa dizer de que bandeja sai esta folha."""


@dataclass
class PrinterChoice:
    printer: str = ""
    devmode: bytes = b""
    copies: int = 1
    paper: str = ""  # A4 ou A5, quando veio da janela Imprimir
    tray: str = ""  # o nome que o driver dá para a bandeja

    @property
    def where(self) -> str:
        """Para contar à pessoa: "Samsung M332x · A5 · Bandeja multiuso"."""
        return " · ".join(part for part in (self.printer, self.paper, self.tray) if part)

    def to_json(self) -> dict:
        return {"printer": self.printer, "devmode": base64.b64encode(self.devmode).decode("ascii")}

    @classmethod
    def from_json(cls, data: dict) -> PrinterChoice:
        try:
            raw = base64.b64decode(str(data.get("devmode") or ""), validate=True)
        except ValueError:
            raw = b""
        return cls(printer=str(data.get("printer") or ""), devmode=raw if valid_devmode(raw) else b"")


def settings_path(data_dir: Path) -> Path:
    return Path(data_dir) / "impressao" / "impressora.json"


def load_choice(data_dir: Path) -> PrinterChoice:
    return _load(settings_path(data_dir))


def _load(path: Path) -> PrinterChoice:
    try:
        return PrinterChoice.from_json(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, AttributeError):
        return PrinterChoice()


def save_choice(data_dir: Path, choice: PrinterChoice) -> None:
    _save(settings_path(data_dir), choice)


def _save(path: Path, choice: PrinterChoice) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(choice.to_json(), ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def valid_devmode(raw: bytes) -> bool:
    if len(raw) < _DM_COPIES_AT + 2:
        return False
    size, extra = struct.unpack_from("<HH", raw, _DM_SIZE_AT)
    return size >= _DM_COPIES_AT + 2 and size + extra == len(raw)


def one_copy(raw: bytes) -> bytes:
    """O SR Studio repete as páginas ele mesmo; a impressora sempre recebe 1 cópia (senão sairia em dobro)."""
    if not valid_devmode(raw):
        return raw
    data = bytearray(raw)
    fields = struct.unpack_from("<I", data, _DM_FIELDS_AT)[0]
    if fields & DM_COPIES:
        struct.pack_into("<h", data, _DM_COPIES_AT, 1)
    return bytes(data)


def with_paper(raw: bytes, paper: str, tray: int | None) -> bytes:
    """A mesma configuração, com outro papel e outra bandeja. ``tray=None`` deixa a bandeja como estava."""
    if not valid_devmode(raw) or len(raw) < _DM_SOURCE_AT + 2:
        return raw
    data = bytearray(raw)
    fields = struct.unpack_from("<I", data, _DM_FIELDS_AT)[0]
    fields = (fields | DM_PAPERSIZE) & ~(DM_PAPERLENGTH | DM_PAPERWIDTH | DM_FORMNAME)  # medida e nome antigos venceriam o papel novo
    struct.pack_into("<h", data, _DM_PAPER_AT, PAPERS[paper])
    if tray is not None:
        fields |= DM_DEFAULTSOURCE
        struct.pack_into("<h", data, _DM_SOURCE_AT, tray)
    struct.pack_into("<I", data, _DM_FIELDS_AT, fields)
    return bytes(data)


def _setting(raw: bytes, field: int, at: int) -> int | None:
    if not valid_devmode(raw) or len(raw) < at + 2 or not struct.unpack_from("<I", raw, _DM_FIELDS_AT)[0] & field:
        return None
    return struct.unpack_from("<h", raw, at)[0]


def paper_of(raw: bytes) -> int | None:
    return _setting(raw, DM_PAPERSIZE, _DM_PAPER_AT)


def tray_of(raw: bytes) -> int | None:
    return _setting(raw, DM_DEFAULTSOURCE, _DM_SOURCE_AT)


def guess_tray(paper: str, found: list[tuple[int, str]]) -> int | None:
    """A5 sai da multiuso e A4 da bandeja normal. None quando o nome das bandejas não deixa claro."""
    trays_only = [(code, name) for code, name in found if code not in _AUTO_BINS and not re.search(r"\bauto", name, re.IGNORECASE)]
    hand = [code for code, name in trays_only if _HAND_FEED.search(name)]
    if paper == "A5":  # a multi puxa várias folhas; a alimentação manual pede uma por vez
        multi = [code for code, name in trays_only if _MULTI.search(name)]
        return multi[0] if multi else hand[0] if hand else None
    normal = [(code, name) for code, name in trays_only if code not in hand]
    first = [code for code, name in normal if _FIRST_TRAY.search(name)]
    return first[0] if first else normal[0][0] if len(normal) == 1 else None


def paper_path(data_dir: Path, paper: str) -> Path:
    return Path(data_dir) / "impressao" / f"impressora-{paper.lower()}.json"


def load_paper(data_dir: Path, paper: str) -> PrinterChoice:
    return _load(paper_path(data_dir, paper))


def save_paper(data_dir: Path, paper: str, choice: PrinterChoice) -> None:
    _save(paper_path(data_dir, paper), choice)


def fit(page_w: float, page_h: float, area_w: int, area_h: int) -> tuple[bool, int, int, int, int]:
    """Onde a página entra no papel: (girar?, x, y, largura, altura), centralizada e sem cortar nada."""
    if page_w <= 0 or page_h <= 0 or area_w <= 0 or area_h <= 0:
        raise PrintingError("A página ou o papel estão com tamanho inválido.")
    rotate = (page_w > page_h) != (area_w > area_h) and abs(page_w - page_h) > 1
    w, h = (page_h, page_w) if rotate else (page_w, page_h)
    scale = min(area_w / w, area_h / h)
    out_w, out_h = max(1, round(w * scale)), max(1, round(h * scale))
    return rotate, (area_w - out_w) // 2, (area_h - out_h) // 2, out_w, out_h


def dib_rows(image) -> tuple[bytes, int]:
    """Pixels no formato que o Windows espera: BGR, de baixo para cima, linhas múltiplas de 4 bytes."""
    rgb = image.convert("RGB")
    stride = (rgb.width * 3 + 3) & ~3
    return rgb.tobytes("raw", "BGR", stride, -1), stride


def devnames(printer: str) -> bytes:
    """O bloco DEVNAMES que deixa a impressora guardada já marcada na janela do Windows."""
    header = 4 * 2
    driver = "winspool\0"
    device = printer + "\0"
    output = "\0"
    offsets = (header // 2, header // 2 + len(driver), header // 2 + len(driver) + len(device), 0)
    return struct.pack("<4H", *offsets) + (driver + device + output).encode("utf-16-le")


# --------------------------------------------------------------------------
# Windows
# --------------------------------------------------------------------------
def available() -> bool:
    return sys.platform == "win32"


def _api():
    import ctypes
    from ctypes import wintypes

    if getattr(_api, "cache", None) is not None:
        return _api.cache

    winspool = ctypes.WinDLL("winspool.drv", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    comdlg32 = ctypes.WinDLL("comdlg32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    H = wintypes.HANDLE

    class PRINTER_INFO_4W(ctypes.Structure):
        _fields_ = [("pPrinterName", wintypes.LPWSTR), ("pServerName", wintypes.LPWSTR), ("Attributes", wintypes.DWORD)]

    class DOCINFOW(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_int), ("lpszDocName", wintypes.LPCWSTR), ("lpszOutput", wintypes.LPCWSTR),
                    ("lpszDatatype", wintypes.LPCWSTR), ("fwType", wintypes.DWORD)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    class PRINTDLGW(ctypes.Structure):
        _fields_ = [("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND), ("hDevMode", H), ("hDevNames", H),
                    ("hDC", wintypes.HDC), ("Flags", wintypes.DWORD), ("nFromPage", wintypes.WORD),
                    ("nToPage", wintypes.WORD), ("nMinPage", wintypes.WORD), ("nMaxPage", wintypes.WORD),
                    ("nCopies", wintypes.WORD), ("hInstance", wintypes.HINSTANCE), ("lCustData", wintypes.LPARAM),
                    ("lpfnPrintHook", ctypes.c_void_p), ("lpfnSetupHook", ctypes.c_void_p),
                    ("lpPrintTemplateName", wintypes.LPCWSTR), ("lpSetupTemplateName", wintypes.LPCWSTR),
                    ("hPrintTemplate", H), ("hSetupTemplate", H)]

    def sig(fn, res, *args):
        fn.restype, fn.argtypes = res, list(args)
        return fn

    api = {
        "ctypes": ctypes, "wintypes": wintypes, "PRINTER_INFO_4W": PRINTER_INFO_4W, "DOCINFOW": DOCINFOW,
        "BITMAPINFOHEADER": BITMAPINFOHEADER, "PRINTDLGW": PRINTDLGW,
        "EnumPrintersW": sig(winspool.EnumPrintersW, wintypes.BOOL, wintypes.DWORD, wintypes.LPWSTR, wintypes.DWORD,
                             ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD)),
        "GetDefaultPrinterW": sig(winspool.GetDefaultPrinterW, wintypes.BOOL, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)),
        "OpenPrinterW": sig(winspool.OpenPrinterW, wintypes.BOOL, wintypes.LPWSTR, ctypes.POINTER(H), ctypes.c_void_p),
        "ClosePrinter": sig(winspool.ClosePrinter, wintypes.BOOL, H),
        "DocumentPropertiesW": sig(winspool.DocumentPropertiesW, wintypes.LONG, wintypes.HWND, H, wintypes.LPWSTR,
                                   ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD),
        "DeviceCapabilitiesW": sig(winspool.DeviceCapabilitiesW, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.WORD,
                                   ctypes.c_void_p, ctypes.c_void_p),
        "CreateDCW": sig(gdi32.CreateDCW, wintypes.HDC, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p),
        "DeleteDC": sig(gdi32.DeleteDC, wintypes.BOOL, wintypes.HDC),
        "StartDocW": sig(gdi32.StartDocW, ctypes.c_int, wintypes.HDC, ctypes.POINTER(DOCINFOW)),
        "EndDoc": sig(gdi32.EndDoc, ctypes.c_int, wintypes.HDC),
        "AbortDoc": sig(gdi32.AbortDoc, ctypes.c_int, wintypes.HDC),
        "StartPage": sig(gdi32.StartPage, ctypes.c_int, wintypes.HDC),
        "EndPage": sig(gdi32.EndPage, ctypes.c_int, wintypes.HDC),
        "GetDeviceCaps": sig(gdi32.GetDeviceCaps, ctypes.c_int, wintypes.HDC, ctypes.c_int),
        "SetStretchBltMode": sig(gdi32.SetStretchBltMode, ctypes.c_int, wintypes.HDC, ctypes.c_int),
        "SetBrushOrgEx": sig(gdi32.SetBrushOrgEx, wintypes.BOOL, wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p),
        "StretchDIBits": sig(gdi32.StretchDIBits, ctypes.c_int, wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                             ctypes.c_void_p, wintypes.UINT, wintypes.DWORD),
        "PrintDlgW": sig(comdlg32.PrintDlgW, wintypes.BOOL, ctypes.POINTER(PRINTDLGW)),
        "CommDlgExtendedError": sig(comdlg32.CommDlgExtendedError, wintypes.DWORD),
        "GlobalAlloc": sig(kernel32.GlobalAlloc, H, wintypes.UINT, ctypes.c_size_t),
        "GlobalLock": sig(kernel32.GlobalLock, ctypes.c_void_p, H),
        "GlobalUnlock": sig(kernel32.GlobalUnlock, wintypes.BOOL, H),
        "GlobalSize": sig(kernel32.GlobalSize, ctypes.c_size_t, H),
        "GlobalFree": sig(kernel32.GlobalFree, H, H),
    }
    _api.cache = api
    return api


def printers() -> list[str]:
    """As impressoras instaladas neste PC (locais e de rede)."""
    if not available():
        return []
    a = _api()
    ctypes, wintypes = a["ctypes"], a["wintypes"]
    flags = 0x2 | 0x4  # PRINTER_ENUM_LOCAL | PRINTER_ENUM_CONNECTIONS
    needed, count = wintypes.DWORD(0), wintypes.DWORD(0)
    a["EnumPrintersW"](flags, None, 4, None, 0, ctypes.byref(needed), ctypes.byref(count))
    if not needed.value:
        return []
    buffer = ctypes.create_string_buffer(needed.value)
    if not a["EnumPrintersW"](flags, None, 4, buffer, needed, ctypes.byref(needed), ctypes.byref(count)):
        return []
    items = ctypes.cast(buffer, ctypes.POINTER(a["PRINTER_INFO_4W"]))
    return [items[i].pPrinterName for i in range(count.value) if items[i].pPrinterName]


def default_printer() -> str:
    if not available():
        return ""
    a = _api()
    ctypes, wintypes = a["ctypes"], a["wintypes"]
    size = wintypes.DWORD(0)
    a["GetDefaultPrinterW"](None, ctypes.byref(size))
    if not size.value:
        return ""
    buffer = ctypes.create_unicode_buffer(size.value)
    return buffer.value if a["GetDefaultPrinterW"](buffer, ctypes.byref(size)) else ""


def _printer_devmode(printer: str, saved: bytes = b"") -> bytes:
    """A configuração da impressora: a guardada (se ainda servir para ela) ou a padrão do driver."""
    a = _api()
    ctypes = a["ctypes"]
    handle = a["wintypes"].HANDLE()
    if not a["OpenPrinterW"](printer, ctypes.byref(handle), None):
        raise PrintingError(f"Não deu para falar com a impressora {printer}. Confira se ela está ligada.")
    try:
        size = a["DocumentPropertiesW"](None, handle, printer, None, None, 0)
        if size <= 0:
            raise PrintingError(f"A impressora {printer} não respondeu.")
        out = ctypes.create_string_buffer(size)
        inp = ctypes.create_string_buffer(saved, len(saved)) if saved else None
        mode = 2 | (8 if inp is not None else 0)  # DM_OUT_BUFFER | DM_IN_BUFFER
        if a["DocumentPropertiesW"](None, handle, printer, out, inp, mode) < 0:
            out = ctypes.create_string_buffer(size)
            if a["DocumentPropertiesW"](None, handle, printer, out, None, 2) < 0:
                raise PrintingError(f"A impressora {printer} não respondeu.")
        return out.raw
    finally:
        a["ClosePrinter"](handle)


def _capability(printer: str, what: int, size: int) -> tuple[int, bytes]:
    """Uma lista do driver: (quantos itens, os bytes). Lista vazia quando ele não informa."""
    if not available():
        return 0, b""
    a = _api()
    ctypes = a["ctypes"]
    count = a["DeviceCapabilitiesW"](printer, None, what, None, None)
    if not 0 < count < 1000:  # -1 (como número sem sinal) = o driver não responde a isto
        return 0, b""
    buffer = ctypes.create_string_buffer(count * size)
    got = a["DeviceCapabilitiesW"](printer, None, what, buffer, None)
    return (min(got, count), buffer.raw) if 0 < got < 1000 else (0, b"")


def trays(printer: str) -> list[tuple[int, str]]:
    """As bandejas da impressora, com o nome que o driver dá para cada uma."""
    count, codes = _capability(printer, 6, 2)  # DC_BINS
    named, names = _capability(printer, 12, 48)  # DC_BINNAMES: 24 letras cada
    found = []
    for index in range(count):
        name = names[index * 48:(index + 1) * 48].decode("utf-16-le", "ignore").split("\0", 1)[0].strip() if index < named else ""
        code = struct.unpack_from("<h", codes, index * 2)[0]
        found.append((code, name or f"Bandeja {code}"))
    return found


def offers(printer: str, paper: str) -> bool:
    """A impressora tem este papel? Driver que não informa a lista conta como sim."""
    count, codes = _capability(printer, 2, 2)  # DC_PAPERS
    return not count or PAPERS[paper] in struct.unpack_from(f"<{count}H", codes)


def paper_settings(printer: str, paper: str, raw: bytes = b"", tray: int | None = None) -> bytes:
    """A configuração pronta e já aceita pelo driver, para a impressora puxar este papel desta bandeja."""
    wanted = with_paper(raw if valid_devmode(raw) else _printer_devmode(printer), paper, tray)
    made = _printer_devmode(printer, wanted)
    if paper_of(made) != PAPERS[paper]:
        raise PaperSetupNeeded(f"A impressora {printer} não aceitou o papel {paper}.")
    return made


def for_paper(data_dir: Path, paper: str) -> PrinterChoice:
    """De onde sai esta folha: a impressora e a bandeja que a pessoa guardou ou, sem isso, a principal com a bandeja reconhecida."""
    saved = load_paper(data_dir, paper)
    if saved.printer:
        if saved.printer not in printers():
            raise PaperSetupNeeded(f"A impressora {saved.printer}, da folha {paper}, não está mais instalada neste PC.")
        if saved.devmode:
            saved.paper, saved.tray = paper, dict(trays(saved.printer)).get(tray_of(saved.devmode), "")
            return saved
    main = resolve(load_choice(data_dir))
    if not offers(main.printer, paper):
        raise PaperSetupNeeded(f"A impressora {main.printer} não tem o papel {paper} na lista dela.")
    found = trays(main.printer)
    tray = guess_tray(paper, found)
    if tray is None and sum(code not in _AUTO_BINS for code, _name in found) > 1:  # com uma bandeja só, não há o que escolher
        raise PaperSetupNeeded(f"Não reconheci pelo nome qual é a bandeja do {paper} nesta impressora. Escolha uma vez e o SR Studio lembra.")
    raw = paper_settings(main.printer, paper, main.devmode, tray)
    return PrinterChoice(printer=main.printer, devmode=raw, paper=paper, tray=dict(found).get(tray_of(raw), ""))


def resolve(choice: PrinterChoice | None) -> PrinterChoice:
    """A impressora para o "Imprimir" direto: a escolhida da última vez, se ainda existir, senão a padrão."""
    installed = printers()
    choice = choice or PrinterChoice()
    if choice.printer and choice.printer in installed:
        return choice
    fallback = default_printer() or (installed[0] if installed else "")
    if not fallback:
        raise PrintingError("Nenhuma impressora instalada neste PC.")
    # "Padrão do Windows" guarda a configuração feita nela; uma impressora que sumiu leva a dela junto.
    return PrinterChoice(printer=fallback, devmode=b"" if choice.printer else choice.devmode, copies=choice.copies)


def choose_printer(owner: int = 0, current: PrinterChoice | None = None) -> PrinterChoice | None:
    """A janela de impressão do Windows: impressora, cópias e "Preferências". None se a pessoa cancelar."""
    if not available():
        raise PrintingError("A impressão direta funciona no Windows.")
    a = _api()
    ctypes = a["ctypes"]
    current = current or PrinterChoice()
    dlg = a["PRINTDLGW"]()
    dlg.lStructSize = ctypes.sizeof(dlg)
    dlg.hwndOwner = owner or None
    # PD_NOSELECTION | PD_NOPAGENUMS | PD_HIDEPRINTTOFILE | PD_NOWARNING
    dlg.Flags = 0x4 | 0x8 | 0x100000 | 0x80
    dlg.nCopies = max(1, int(current.copies or 1))
    dlg.nMinPage = dlg.nMaxPage = dlg.nFromPage = dlg.nToPage = 1

    def global_copy(raw: bytes):
        handle = a["GlobalAlloc"](0x0002, len(raw))  # GMEM_MOVEABLE
        pointer = a["GlobalLock"](handle)
        ctypes.memmove(pointer, raw, len(raw))
        a["GlobalUnlock"](handle)
        return handle

    if current.printer:
        dlg.hDevNames = global_copy(devnames(current.printer))
        if current.devmode:
            dlg.hDevMode = global_copy(current.devmode)
    try:
        if not a["PrintDlgW"](ctypes.byref(dlg)):
            if a["CommDlgExtendedError"]():
                raise PrintingError("O Windows não abriu a janela de impressão. Confira se há impressora instalada.")
            return None

        def read(handle) -> bytes:
            if not handle:
                return b""
            size = a["GlobalSize"](handle)
            pointer = a["GlobalLock"](handle)
            try:
                return ctypes.string_at(pointer, size)
            finally:
                a["GlobalUnlock"](handle)

        names = read(dlg.hDevNames)
        devmode = read(dlg.hDevMode)
        printer = ""
        if len(names) >= 8:
            offset = struct.unpack_from("<H", names, 2)[0] * 2
            printer = names[offset:].decode("utf-16-le").split("\0", 1)[0]
        if len(devmode) > _DM_EXTRA_AT + 2:
            size, extra = struct.unpack_from("<HH", devmode, _DM_SIZE_AT)
            devmode = devmode[: size + extra]
        if not valid_devmode(devmode):
            devmode = b""
        return PrinterChoice(printer=printer or current.printer, devmode=devmode, copies=max(1, int(dlg.nCopies or 1)))
    finally:
        for handle in (dlg.hDevMode, dlg.hDevNames):
            if handle:
                a["GlobalFree"](handle)


def printer_preferences(owner: int, choice: PrinterChoice) -> PrinterChoice | None:
    """Abre as Preferências do driver (papel, qualidade, bandeja...) da impressora escolhida. None se cancelar."""
    if not available():
        raise PrintingError("A configuração da impressora funciona no Windows.")
    printer = choice.printer or default_printer()
    if not printer:
        raise PrintingError("Nenhuma impressora instalada neste PC.")
    a = _api()
    ctypes = a["ctypes"]
    current = _printer_devmode(printer, choice.devmode if choice.printer == printer else b"")
    handle = a["wintypes"].HANDLE()
    if not a["OpenPrinterW"](printer, ctypes.byref(handle), None):
        raise PrintingError(f"Não deu para falar com a impressora {printer}. Confira se ela está ligada.")
    try:
        out = ctypes.create_string_buffer(len(current))
        inp = ctypes.create_string_buffer(current, len(current))
        answer = a["DocumentPropertiesW"](owner or None, handle, printer, out, inp, 2 | 4 | 8)  # OUT | PROMPT | IN
    finally:
        a["ClosePrinter"](handle)
    if answer != 1:  # IDOK
        return None
    return PrinterChoice(printer=choice.printer, devmode=out.raw)


def print_pdf(pdf: Path, choice: PrinterChoice, *, title: str = "Plaquinhas SR Studio", output: str | None = None,
              on_page: Callable[[int, int], None] | None = None) -> int:
    """Manda o PDF para a impressora escolhida. Devolve quantas folhas foram enviadas.

    ``output`` é só para testes: grava num arquivo em vez de mandar para o papel (ex.: Microsoft Print to PDF).
    """
    if not available():
        raise PrintingError("A impressão direta funciona no Windows.")
    import pypdfium2 as pdfium

    a = _api()
    ctypes = a["ctypes"]
    pdf = Path(pdf)
    if not pdf.is_file():
        raise PrintingError("O arquivo das plaquinhas não foi encontrado.")
    devmode = one_copy(_printer_devmode(choice.printer, choice.devmode))
    mode_buffer = ctypes.create_string_buffer(devmode, len(devmode))
    hdc = a["CreateDCW"]("WINSPOOL", choice.printer, None, mode_buffer)
    if not hdc:
        raise PrintingError(f"Não deu para abrir a impressora {choice.printer}.")
    document = pdfium.PdfDocument(str(pdf))
    sent = 0
    started = False
    try:
        info = a["DOCINFOW"]()
        info.cbSize = ctypes.sizeof(info)
        info.lpszDocName = title
        info.lpszOutput = output
        if a["StartDocW"](hdc, ctypes.byref(info)) <= 0:
            raise PrintingError(f"A impressora {choice.printer} recusou o trabalho. Confira se ela está pronta.")
        started = True
        area_w, area_h = a["GetDeviceCaps"](hdc, 8), a["GetDeviceCaps"](hdc, 10)  # HORZRES, VERTRES
        dpi = max(a["GetDeviceCaps"](hdc, 88), a["GetDeviceCaps"](hdc, 90), 72)  # LOGPIXELSX/Y
        total = len(document) * max(1, choice.copies)
        for _copy in range(max(1, choice.copies)):
            for index in range(len(document)):
                page = document[index]
                try:
                    page_w, page_h = page.get_size()
                    rotate, x, y, out_w, out_h = fit(page_w, page_h, area_w, area_h)
                    shrink = min(1.0, MAX_RENDER_DPI / dpi)
                    scale = (out_h if rotate else out_w) / page_w * shrink
                    bitmap = page.render(scale=scale)
                    try:
                        image = bitmap.to_pil()
                    finally:
                        bitmap.close()
                finally:
                    page.close()
                if rotate:
                    image = image.rotate(90, expand=True)
                bits, _stride = dib_rows(image)
                header = a["BITMAPINFOHEADER"]()
                header.biSize = ctypes.sizeof(header)
                header.biWidth, header.biHeight = image.width, image.height
                header.biPlanes, header.biBitCount = 1, 24
                if a["StartPage"](hdc) <= 0:
                    raise PrintingError("A impressora parou no meio. Confira papel e tinta e tente de novo.")
                a["SetStretchBltMode"](hdc, 4)  # HALFTONE: reduz sem serrilhar
                a["SetBrushOrgEx"](hdc, 0, 0, None)
                done = a["StretchDIBits"](hdc, x, y, out_w, out_h, 0, 0, image.width, image.height, bits,
                                          ctypes.byref(header), 0, 0x00CC0020)
                if a["EndPage"](hdc) <= 0 or done == 0:
                    raise PrintingError("A impressora parou no meio. Confira papel e tinta e tente de novo.")
                sent += 1
                if on_page is not None:
                    on_page(sent, total)
        a["EndDoc"](hdc)
        started = False
        return sent
    finally:
        if started:
            a["AbortDoc"](hdc)
        document.close()
        a["DeleteDC"](hdc)


__all__ = ["PAPERS", "PaperSetupNeeded", "PrinterChoice", "PrintingError", "available", "choose_printer", "default_printer", "devnames",
           "dib_rows", "fit", "for_paper", "guess_tray", "load_choice", "load_paper", "offers", "one_copy", "paper_of", "paper_settings", "print_pdf",
           "printer_preferences", "printers", "resolve", "save_choice", "save_paper", "settings_path", "tray_of", "trays", "valid_devmode", "with_paper"]
