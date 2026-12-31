#!/usr/bin/env python3
"""Tenta quebrar o SR Studio: clica, digita e troca de tela sem parar, com arquivos bons e estragados, e mede onde a janela trava.

    xvfb-run python tools/stress_app.py --seed 7 --steps 1500 --products 40

Nada sai do computador: os sites (CISS, Scanntech, Clube) são os de mentira dos testes, e abrir arquivo, impressora e navegador só são anotados.
O mesmo ``--seed`` refaz os mesmos cliques. O resultado é um JSON com os erros, os travamentos (com o ponto do código) e os últimos passos.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import random
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEIRD = ["", " ", "0", "-1", "9,99", "1.234,56", "99999999999999999999", "abc", "ç ã é ' \" \\ /", "😀🍌", "7891000100103", "86", "A" * 400, "\n\n", "%s {0} $x", "31/02/2027", "01/01/2027", "R$ 5", "1e999", "nan", "../../x", "banana prata 2\ntomate\nlimão", "<b>x</b>", "ﷺ", "\u202eabc"]
KEYS = ["<Return>", "<Escape>", "<Delete>", "<space>", "<Down>", "<Up>", "<Tab>", "<Control-a>", "<Control-z>", "<Control-s>", "<Control-k>", "<Alt-Key-1>", "<Alt-Key-4>", "<Alt-Key-6>", "<F5>", "<Prior>", "<Next>", "<Home>", "<End>", "<plus>", "<minus>"]


def samples(folder: Path, rng: random.Random, many: int = 400) -> list[Path]:
    """Arquivos para as janelas de abrir: planilhas boas, enormes, vazias e estragadas, PDF, foto e projeto."""
    from openpyxl import Workbook
    from PIL import Image

    folder.mkdir(parents=True, exist_ok=True)

    def sheet(name: str, rows: list, title="OFERTA FIM DE SEMANA 31/12/2026 A 01/01/2027", head=("codigos", "ENTRADA", "PRODUTO", "VENDA", "PROMOÇÃO", "CLUBE", "LIMITE")) -> Path:
        book = Workbook()
        page = book.active
        page.append([title])
        page.append(list(head))
        for row in rows:
            page.append(list(row))
        book.save(folder / name)
        return folder / name

    names = ["ARROZ VASCONCELOS 5KG", "AGUA DE COCO DUCOCO 1L", "MAIONESE HELLMANNS 500G", "SHAMPOO SEDA 325ML", "LEITE CONDENSADO DELTA 395G", "LENTILHA KODILAR 500G", "TODDY 750G", "CERVEJA SKOL LATA 350ML", "BANANA PRATA", "ASA FRANGO KG"]
    good = [(7890000000000 + n, "UN", f"{names[n % 10]} {n}", 20 + n % 9, 10 + n % 7, 9 if n % 4 == 0 else None, 6 if n % 5 == 0 else None) for n in range(12)]
    files = [sheet("boa.xlsx", good), sheet("grande.xlsx", [(7890000000000 + n, "UN", f"{names[n % 10]} {n}", 20, 10, None, None) for n in range(many)]),
             sheet("vazia.xlsx", []), sheet("sem_cabecalho.xlsx", good, head=("x", "y", "z")),
             sheet("esquisita.xlsx", [(None, None, None, None, None), ("=1/0", "UN", "=A1", "=B2", "#REF!"), ("abc", 5, "X" * 5000, "dez", -3), (1.5, "KG", "😀 BANANA", 1e300, "9,9,9"), (True, "UN", None, "R$ 5", "5 reais")])]
    whole = (folder / "boa.xlsx").read_bytes()
    for name, data in {"cortada.xlsx": whole[:len(whole) // 2], "zero.xlsx": b"", "lixo.xlsx": bytes(rng.randrange(256) for _ in range(3000)), "texto.csv": "codigo;produto;preço\n1;BANANA;5,99\n".encode("latin-1"),
                       "lixo.pdf": b"%PDF-1.4 lixo", "zero.pdf": b"", "lixo.pptx": b"PK\x03\x04lixo", "lixo.png": b"\x89PNG lixo", "projeto.srproj": b"{", "projeto2.srproj": b"[]", "lista.txt": b"banana\ntomate"}.items():
        (folder / name).write_bytes(data)
        files.append(folder / name)
    Image.new("RGB", (900, 700), "red").save(folder / "foto.png")
    Image.new("RGBA", (9000, 9000), (1, 2, 3, 0)).save(folder / "foto_enorme.png")
    Image.new("CMYK", (300, 200)).save(folder / "foto_cmyk.jpg")
    return [*files, folder / "foto.png", folder / "foto_enorme.png", folder / "foto_cmyk.jpg", folder / "nao_existe.xlsx", folder]


class Watch(threading.Thread):
    """De outra thread, vê quando a janela para de responder e guarda onde ela estava."""

    def __init__(self, limit: float) -> None:
        super().__init__(daemon=True)
        self.limit, self.beat, self.main, self.stalls, self.done = limit, time.perf_counter(), threading.main_thread().ident, [], False
        self.step = ""
        self.step_mb, self.heavy, self.told_stuck = 600, [], False

    def memory(self) -> None:
        """Passou de um degrau de memória: guarda o que cada linha estava fazendo naquele instante."""
        used = Breaker.used()
        if used > self.step_mb:
            self.step_mb = used + 250
            names = {thread.ident: thread.name for thread in threading.enumerate()}
            self.heavy.append((round(used), self.step, {names.get(ident, "?"): " < ".join(f"{Path(f.filename).name}:{f.lineno}:{f.name}" for f in reversed(traceback.extract_stack(frame)[-14:]))
                                                       for ident, frame in sys._current_frames().items() if names.get(ident) not in ("MainThread", self.name)}))
            print("MEMORIA", self.heavy[-1], flush=True)

    def run(self) -> None:
        while not self.done:
            time.sleep(.04)
            self.memory()
            began, stacks = self.beat, collections.Counter()
            while time.perf_counter() - began > self.limit and self.beat == began and not self.done:
                frame = sys._current_frames().get(self.main)
                stacks["|".join(f"{Path(f.filename).name}:{f.lineno}:{f.name}" for f in traceback.extract_stack(frame) if "srstudio" in f.filename)[-900:]] += 1
                time.sleep(.03)
                if time.perf_counter() - self.beat > 25 and not self.told_stuck:  # parou de vez: mostra onde, na hora
                    self.told_stuck = True
                    print("PAROU", self.step, flush=True)
                    import faulthandler
                    faulthandler.dump_traceback(all_threads=True)
                    sys.stderr.flush()
            if stacks:
                self.stalls.append({"segundos": round(self.beat - began, 2), "passo": self.step, "onde": stacks.most_common(1)[0][0]})


class Breaker:
    def __init__(self, app, rng: random.Random, files: list[Path], steps: int, watch: Watch, pages: list[str], sites: dict) -> None:
        self.app, self.rng, self.files, self.left, self.watch, self.pages, self.sites = app, rng, files, steps, watch, pages, sites
        self.trail: collections.deque[str] = collections.deque(maxlen=14)
        self.count: collections.Counter[str] = collections.Counter()
        self.most, self.jumps = self.used(), []

    # ---- O laço roda por ``after``: continua valendo dentro das janelas que esperam resposta
    def start(self) -> None:
        self.app.after(300, self.tick)
        self.beat()

    def beat(self) -> None:
        self.watch.beat = time.perf_counter()
        if not self.watch.done:
            self.app.after(20, self.beat)

    def tick(self) -> None:
        if self.left <= 0:
            self.watch.done = True
            self.app.after(50, self.app.quit)
            return
        self.left -= 1
        self.app.after(self.rng.choice((1, 5, 25, 60)), self.tick)
        try:
            self.act()
        except self.app.tk_error as error:
            if "invalid command name" not in str(error) and "bad window path" not in str(error):  # o próprio clique fechou a tela
                raise

    def note(self, text: str) -> None:
        self.trail.append(text)
        used = self.used()
        if used > self.most + 40:  # um passo que gastou muita memória de uma vez: antes dele, o que estava sendo feito
            self.jumps.append((round(self.most), round(used), list(self.trail)[-5:]))
        self.most = max(self.most, used)
        self.watch.step = text

    @staticmethod
    def used() -> float:
        """Memória de agora em MB (só no Linux, onde este teste roda)."""
        try:
            return int(Path("/proc/self/statm").read_text().split()[1]) * 4096 / 1048576
        except OSError:
            return 0.0

    def widgets(self) -> list:
        """O que a pessoa alcança: se há janela aberta por cima, só ela (quase sempre)."""
        tops = [w for w in self.app.winfo_children() if w.winfo_class() == "Toplevel" and w.winfo_ismapped()]
        for top in list(tops):
            tops += [w for w in top.winfo_children() if w.winfo_class() == "Toplevel" and w.winfo_ismapped()]
        root, found = (tops[-1] if tops and self.rng.random() < .85 else self.app), []

        def walk(widget) -> None:
            for child in widget.winfo_children():
                if child.winfo_ismapped() and child.winfo_class() != "Toplevel":
                    found.append(child)
                    walk(child)
        walk(root)
        self.top = tops[-1] if tops else None
        return found

    def act(self) -> None:
        rng = self.rng
        dice = rng.random()
        if dice < .045:
            page = rng.choice(self.pages)
            self.note(f"tela {page}")
            self.count[page] += 1
            self.app.navigate(page)
            return
        if dice < .06:
            size = rng.choice(("1366x768", "1024x640", "1920x1050", "900x600"))
            self.note(f"tamanho {size}")
            self.app.geometry(size)
            return
        if dice < .07:
            mode = rng.choice(("", "", "", "500", "html", "login", "queda", "lento", "lento"))
            self.note(f"CISS {mode or 'normal'}")
            self.sites["ciss"].mode = "" if mode == "lento" else mode
            self.sites["demora"][0] = 4.0 if mode == "lento" else 0.0
            return
        found = self.widgets()
        if self.top is not None and dice < .12:
            self.note(f"fecha janela {self.top.title()[:30]}")
            closing = self.top.protocol("WM_DELETE_WINDOW")
            if closing:
                self.top.tk.call(closing)
            elif not self.top.overrideredirect():  # sem moldura não há X para clicar
                self.top.destroy()
            return
        if not found:
            return
        kinds = {"TButton": 9, "Button": 9, "TMenubutton": 6, "Menubutton": 6, "TEntry": 7, "Entry": 7, "Text": 5, "TCombobox": 7, "Treeview": 14, "TCheckbutton": 5, "Checkbutton": 5, "TSpinbox": 4, "Canvas": 2, "Label": 2, "Frame": 1, "TScale": 2}
        widget = rng.choices(found, [kinds.get(w.winfo_class(), 1) for w in found])[0]
        kind, name = widget.winfo_class(), ""
        try:
            name = str(widget.cget("text"))[:40]
        except self.app.tk_error:
            pass
        self.note(f"{kind} {name!r}")
        x, y = rng.randrange(max(1, widget.winfo_width())), rng.randrange(max(1, widget.winfo_height()))
        if kind in ("TButton", "Button", "TCheckbutton", "Checkbutton"):
            widget.invoke()
        elif kind in ("TMenubutton", "Menubutton"):
            self.menu(widget)
        elif kind in ("TEntry", "Entry", "TSpinbox"):
            text = rng.choice(WEIRD)
            self.note(f"digita {text[:20]!r}")
            widget.focus_force()
            if rng.random() < .7:
                widget.delete(0, "end")
            widget.insert("end", text)
            widget.event_generate(rng.choice(("<Return>", "<FocusOut>", "<KeyRelease>")))
        elif kind == "Text":
            text = rng.choice(WEIRD)
            self.note(f"digita no texto {text[:20]!r}")
            widget.focus_force()
            widget.insert("end", text + "\n")
        elif kind == "TCombobox":
            values = widget.cget("values")
            if values:
                widget.current(rng.randrange(len(values)))
                self.note(f"escolhe {str(widget.get())[:30]!r}")
                widget.event_generate("<<ComboboxSelected>>")
        elif kind == "Treeview":
            self.table(widget)
        else:
            button = rng.choice((1, 1, 1, 3))
            for event in (f"<ButtonPress-{button}>", f"<ButtonRelease-{button}>"):
                if widget.winfo_exists():
                    widget.event_generate(event, x=x, y=y, rootx=widget.winfo_rootx() + x, rooty=widget.winfo_rooty() + y)
        if rng.random() < .12 and widget.winfo_exists():
            key = rng.choice(KEYS)
            self.note(f"tecla {key}")
            widget.focus_force()
            widget.event_generate(key)

    def table(self, tree) -> None:
        rows = tree.get_children()
        if not rows:
            return
        row = self.rng.choice(rows)
        tree.see(row)
        self.app.update_idletasks()
        box = tree.bbox(row, self.rng.choice(tree.cget("columns") or ("#0",)))
        what = self.rng.choice(("clique", "clique", "clique", "duplo", "direito", "todos", "tecla"))
        self.note(f"tabela {what} linha {row}")
        if what == "todos":
            tree.selection_set(rows)
        elif what == "tecla":
            tree.selection_set(row)
            tree.focus(row)
            tree.focus_force()
            tree.event_generate(self.rng.choice((*KEYS, "<Key-5>", "<Key-0>")))
        elif box:
            place = {"x": box[0] + 4, "y": box[1] + 5, "rootx": tree.winfo_rootx() + box[0] + 4, "rooty": tree.winfo_rooty() + box[1] + 5}
            button = 3 if what == "direito" else 1
            for event in (f"<ButtonPress-{button}>", f"<ButtonRelease-{button}>", *((f"<ButtonPress-{button}>", f"<ButtonRelease-{button}>") if what == "duplo" else ())):
                if tree.winfo_exists():
                    tree.event_generate(event, **place)

    def menu(self, widget) -> None:
        import tkinter as tk
        name = str(widget.cget("menu"))
        if not name:
            widget.event_generate("<Button-1>")
            return
        self.pick(widget.nametowidget(name) if not name.startswith("#") else None, tk)

    def pick(self, menu, tk) -> None:
        if menu is None or menu.index("end") is None:
            return
        for _ in range(6):
            index = self.rng.randrange(menu.index("end") + 1)
            if menu.type(index) in ("command", "checkbutton", "radiobutton") and str(menu.entrycget(index, "state")) != "disabled":
                self.note(f"menu {menu.entrycget(index, 'label')[:40]!r}")
                menu.invoke(index)
                return
            if menu.type(index) == "cascade":
                self.pick(menu.nametowidget(menu.entrycget(index, "menu")), tk)
                return


def spoil(rng: random.Random, chance: float, outside: collections.Counter) -> None:
    """De vez em quando gravar falha. No Windows da loja isso acontece: o antivírus ou o Excel seguram o arquivo."""
    import builtins
    import io
    real_open, real_replace = builtins.open, os.replace

    def fails(what: str, path) -> None:
        if rng.random() < chance and "erros" not in str(path) and str(path).startswith(str(Path.home())):
            outside.update([f"gravação recusada: {what} {Path(str(path)).name[:40]}"])
            raise rng.choice((PermissionError(13, "O arquivo já está sendo usado por outro processo", str(path)), OSError(28, "No space left on device", str(path))))

    def opened(file, mode="r", *rest, **more):
        if any(letter in mode for letter in "wax+"):
            fails("abrir", file)
        return real_open(file, mode, *rest, **more)

    def replaced(source, target, **more):
        fails("trocar", target)
        return real_replace(source, target, **more)
    builtins.open = io.open = opened
    os.replace = replaced


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--steps", type=int, default=800)
    parser.add_argument("--products", type=int, default=12)
    parser.add_argument("--home", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--stall", type=float, default=.35, help="a partir de quantos segundos sem responder é travamento")
    parser.add_argument("--pages", default="")
    parser.add_argument("--gc", type=int, default=0, help="recolhe a memória muito mais vezes, em qualquer linha: acha travamento raro")
    parser.add_argument("--chaos", type=float, default=0, help="chance de uma gravação falhar, como arquivo aberto no Excel, antivírus ou disco cheio")
    parser.add_argument("--tour", action="store_true", help="só abre cada tela uma vez, sem clicar")
    args = parser.parse_args()
    home = (args.home or Path(tempfile.mkdtemp(prefix="sr-quebra-"))).resolve()
    home.mkdir(parents=True, exist_ok=True)
    os.environ.update(SR_STUDIO_SKIP_LOGIN="1", APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
    rng = random.Random(args.seed)
    files = samples(home / "arquivos", rng)

    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog
    import webbrowser

    outside, said, errors = collections.Counter(), collections.Counter(), collections.OrderedDict()
    noticed, samples_of = collections.Counter(), {}

    def answer(kind, options):
        def ask(title="", message="", *_args, **_more):
            said[f"{kind} {title}: {str(message)[:160]}"] += 1
            return rng.choice(options)
        return ask
    for kind, options in {"showinfo": ("ok",), "showwarning": ("ok",), "showerror": ("ok",), "askyesno": (True, True, False), "askokcancel": (True, False), "askyesnocancel": (True, False, None), "askretrycancel": (False,), "askquestion": ("yes", "no")}.items():
        setattr(messagebox, kind, answer(kind, options))
    filedialog.askopenfilename = lambda **_more: str(rng.choice([*files, ""]))
    filedialog.askopenfilenames = lambda **_more: tuple(map(str, rng.sample(files, rng.randrange(0, 4))))
    filedialog.asksaveasfilename = lambda **more: str(rng.choice([home / "saida" / f"x{more.get('defaultextension', '')}", home / f"y{more.get('defaultextension', '')}", home / "nao" / "existe" / "z.pdf", ""]))
    filedialog.askdirectory = lambda **_more: str(rng.choice([home / "arquivos", home / "nada", ""]))
    simpledialog.askstring = lambda *_args, **_more: rng.choice([*WEIRD, None])
    simpledialog.askinteger = lambda *_args, **_more: rng.choice([0, 1, 5, 999, None])
    webbrowser.open = lambda url, *_args, **_more: outside.update([f"navegador {url[:80]}"]) or True
    os.startfile = lambda path, *_args: outside.update([f"abre {Path(path).suffix}"])
    real_popen = subprocess.Popen

    class NoStudio(real_popen):
        def __init__(self, command, *rest, **more) -> None:
            text = " ".join(map(str, command)) if isinstance(command, (list, tuple)) else str(command)
            outside.update([f"programa {text[:90]}"])
            super().__init__([sys.executable, "-c", "raise SystemExit(3)"], *rest, **{key: value for key, value in more.items() if key in ("stdin", "stdout", "stderr", "text", "encoding", "errors")})
    subprocess.Popen = NoStudio

    from test_ponte_ciss_153 import PASSWORD, Site
    from test_scanntech_202 import SECRET
    from test_scanntech_202 import Site as Scan
    import clube_de_mentira

    from srstudio.app import cartazes_productivity, turbo_posters
    from srstudio.app.design import NAVIGATION
    from srstudio.core.models import Product
    from srstudio.products import ciss, club

    from srstudio.posters import printing
    printing.choose_printer = lambda _owner=0, current=None: outside.update(["escolher impressora"]) or rng.choice((None, current))  # a janela é do Windows e espera uma pessoa
    printing.printer_preferences = lambda _owner, _choice: None
    printing.print_pdf = lambda pdf, *_rest, **_more: outside.update([f"imprimir {Path(pdf).suffix}"]) or time.sleep(.3)
    site, fake_club, delay = Site(), clube_de_mentira.FakeClub(), [0.0]
    from urllib.request import OpenerDirector
    plain_open = OpenerDirector.open

    def slow_open(self, *rest, **more):  # internet ruim: a resposta demora; se for na linha da janela, ela trava e o vigia vê
        time.sleep(delay[0])
        return plain_open(self, *rest, **more)
    OpenerDirector.open = slow_open
    ciss._ALLOWED = {key: (method, site.port, path) for key, (method, _port, path) in ciss._ALLOWED.items()}
    club.SITE = fake_club.url
    turbo_posters.advanced.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    turbo_posters.advanced.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    if args.gc:
        import gc
        gc.set_threshold(args.gc, 2, 2)
    watch = Watch(args.stall)
    began = time.perf_counter()
    app = turbo_posters.SRStudioTurboPosters()
    opened = round(time.perf_counter() - began, 2)
    app.tk_error = tk.TclError
    app._close = lambda: None
    app.geometry("1366x768+0+0")
    breaker_box: list[Breaker] = []

    def broke(where: str, kind, value, trace) -> None:
        text = "".join(traceback.format_exception(kind, value, trace))
        place = next((f"{Path(f.filename).name}:{f.lineno}" for f in reversed(traceback.extract_tb(trace)) if "srstudio" in f.filename), "?")
        key = f"{kind.__name__} {place}"
        if where.startswith("registro") or where == "entrada":  # o programa percebeu e avisou a pessoa: só fica anotado
            noticed[key] += 1
            samples_of.setdefault(key, text[-1500:])
            return
        errors.setdefault(key, {"onde": where, "texto": text[-2600:], "passos": list(breaker_box[0].trail) if breaker_box else [], "vezes": 0})["vezes"] += 1
    type(app).report_callback_exception = lambda _self, kind, value, trace: broke("clique", kind, value, trace)
    threading.excepthook = lambda info: broke("tarefa", info.exc_type, info.exc_value, info.exc_traceback)
    from srstudio.diagnostics import error_log
    kept = error_log.log_error

    def noted(directory, where, kind, value, trace):
        broke(f"registro: {where}", kind, value, trace)
        return kept(directory, where, kind, value, trace)
    error_log.log_error = noted
    try:
        app.ciss.login("127.0.0.1", "lucas", PASSWORD)
        app.scanntech._open = Scan()
        app.scanntech.login("loja", SECRET)
    except Exception:  # noqa: BLE001 - com arquivos estragados de propósito, a entrada pode não dar; as telas precisam abrir mesmo assim
        broke("entrada", *sys.exc_info())
    made = [Product(code=str(7890000000000 + n), original_name=f"PRODUTO DE TESTE {n} 500G", price=f"{5 + n % 40},90", app_price=f"{4 + n % 40},90" if n % 3 == 0 else None, validity="31/12/2026 A 01/01/2027", source="promotion_workbook") for n in range(args.products)]
    app.project.products.extend(made)
    app.project.settings["poster_queues"] = {"promotion": [item.id for item in made], "wholesale": [item.id for item in made[:args.products // 2]]}
    pages = [name for name in (args.pages.split(",") if args.pages else [name for name, _icon in NAVIGATION]) if name]
    breaker = Breaker(app, rng, files, 0 if args.tour else args.steps, watch, pages, {"ciss": site, "demora": delay})
    breaker_box.append(breaker)
    times: dict[str, float] = {}

    def tour() -> None:
        for name in pages:
            app.after(1, lambda: None)
            began = time.perf_counter()
            breaker.note(f"tela {name}")
            try:
                app.navigate(name)
                app.update()
            except Exception:  # noqa: BLE001
                broke("abrir tela", *sys.exc_info())
            times[name] = round(time.perf_counter() - began, 3)
            end = time.perf_counter() + (.5 if args.steps > 100 else .12)
            while time.perf_counter() < end:
                app.update()
                watch.beat = time.perf_counter()
                time.sleep(.01)
    if args.chaos:
        spoil(rng, args.chaos, outside)
    watch.beat = time.perf_counter()
    watch.start()
    tour()
    breaker.start()
    app.mainloop()
    watch.done = True
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except ImportError:  # Windows
        peak = 0
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # no Windows, um passo com emoji derrubava o relatório
    report = {"seed": args.seed, "abrir": opened, "telas": times, "memoria_mb": peak, "saltos": breaker.jumps, "agora_mb": round(breaker.used()), "erros": errors,
              "travou": sorted(watch.stalls, key=lambda item: -item["segundos"])[:40], "avisos": dict(said.most_common(60)), "fora": dict(outside), "anotados": {key: [count, samples_of[key]] for key, count in noticed.items()}}
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("seed", "abrir", "telas", "memoria_mb")}, ensure_ascii=False))
    for key, item in errors.items():
        print("DETALHE", key, item["passos"], item["texto"], sep="\n")
    print("ERROS", {key: value["vezes"] for key, value in errors.items()})
    print("ANOTADOS", dict(noticed))
    print("TRAVOU", len(watch.stalls), [(item["segundos"], item["passo"], item["onde"].split("|")[-1]) for item in report["travou"][:12]])
    sys.stdout.flush()
    os._exit(1 if errors else 0)


if __name__ == "__main__":
    raise SystemExit(main())
