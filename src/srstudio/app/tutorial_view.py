"""Tutorial do primeiro acesso: mostra cada aba do menu, uma por vez, por cima do programa.

Aparece uma vez para cada pessoa em cada PC, depois da pergunta da senha. Dá para pular, e o menu do
perfil abre de novo quando quiser. Só mostra as abas que a conta da pessoa pode abrir.
"""
from __future__ import annotations

import json
import os
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageGrab, ImageTk

from srstudio import access
from srstudio.app import shell_look as shell
from srstudio.app.brand import brand_dir
from srstudio.app.look import icon_image, rounded
from srstudio.app.notices import _face, wrap

INK, MUTED, WHITE = "#152033", "#5B6880", (255, 255, 255, 255)
SHADE = (8, 18, 44)
CARD_W, ART_H = 440, 140


@dataclass(frozen=True, slots=True)
class Step:
    target: str  # a aba do menu; "@celular" e "@perfil" ficam na barra de cima; vazio fica no meio da tela
    title: str
    text: str
    tips: tuple[str, ...]
    art: str
    color: str
    icon: str


def _tab(name: str, text: str, tips: tuple[str, ...], art: str) -> Step:
    return Step(name, shell.shown_name(name), text, tips, art, shell.tone_of(name), shell.ICONS[name])


STEPS = (
    Step("", "Bem-vindo ao SR Studio!", "Em um minuto você conhece cada aba do menu.",
         ("Clique em Próximo ou use as setas do teclado", "Pode pular agora e ver depois, clicando no seu nome"), "boas-vindas", shell.LOGO_BLUE, "certo"),
    _tab("Promoções", "Os cartazes de oferta, feitos a partir da planilha.",
         ("Clique em Importar planilha", "Confira nome e preço na tabela; a prévia fica ao lado", "Clique em Imprimir ou em Gerar PDF"), "promocoes"),
    _tab("Atacado", "Os cartazes com preço de varejo e preço de atacado.",
         ("Importe o relatório 782 ou o Excel", "Confira a quantidade mínima e os dois preços", "Imprima tudo de uma vez"), "atacado"),
    _tab("Cartaz manual", "Um cartaz rápido, sem precisar de planilha.",
         ("Escolha o modelo, na parte de cima", "Preencha nome, preço e validade", "Imprima, ou junte vários na lista"), "cartaz-manual"),
    _tab("Início", "O resumo da semana e do projeto que está aberto.",
         ("Veja quais encartes da semana faltam fazer", "Clique em Importar campanha para trazer a planilha do encarte"), "inicio"),
    _tab("Encartes Studio", "Aqui você monta os encartes. Ele abre em outra janela.",
         ("Clique em Montar automaticamente e escolha o encarte", "Ajuste o que quiser arrastando com o mouse", "Exporte a imagem pronta para divulgar"), "estudio"),
    _tab("Biblioteca", "Produtos, fotos, planilhas e modelos em um só lugar.",
         ("Em Imagens, veja os produtos sem foto e coloque a certa", "A foto escolhida aparece nos próximos encartes"), "biblioteca"),
    _tab("Central 5.0", "O que precisa de atenção hoje.",
         ("Consulte um preço pelo nome ou pelo código", "Imprima de novo os últimos cartazes, sem refazer"), "central"),
    _tab("Configurações", "O SR Studio do seu jeito.",
         ("Modo noturno e som dos avisos", "Impressora e pasta dos PDFs", "Cópia de segurança"), "configuracoes"),
    Step("@celular", "Solicitações Android", "Os cartazes pedidos pelo aplicativo do celular chegam aqui.",
         ("O programa avisa quando chega um pedido", "Confira, aprove e imprima"), "celular", "#7C3AED", "celular"),
    Step("@perfil", "Seu nome", "Clique no seu nome para abrir as opções da sua conta.",
         ("Troque a sua senha quando quiser", "Veja este tutorial de novo", "Os avisos ficam guardados no sininho, ao lado"), "perfil", shell.LOGO_BLUE, "usuarios"),
)
NEEDS = {"@celular": "posters"}


def steps_for(may_open: Callable[[str], bool], name: str = "") -> list[Step]:
    """Os passos de quem entrou: aba que a conta não abre não é explicada."""
    found = [step for step in STEPS if step.target not in NEEDS and may_open(step.target) or step.target in NEEDS and access.can(NEEDS[step.target])]
    first = (name or "").strip().split(" ")[0]
    if first:
        hello = found[0]
        found[0] = Step(hello.target, f"Olá, {first}!", f"Este é o SR Studio. {hello.text}", hello.tips, hello.art, hello.color, hello.icon)
    return found


class SeenTutorial:
    """Quem já viu o tutorial neste PC."""

    def __init__(self, door: access.Door, path: Path | None = None) -> None:
        self.path = path or door.path.with_name("tutorial.json")
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
            self.people = {str(item) for item in found["seen"]}
        except (OSError, ValueError, KeyError, TypeError):
            # Primeira vez desta versão: quem já entrava neste PC não está começando agora.
            self.people = set(door.data.get("known") or {})
            self._save()

    def pending(self, username: str) -> bool:
        return bool(username) and username not in self.people

    def done(self, username: str) -> None:
        if self.pending(username):
            self.people.add(username)
            self._save()

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps({"seen": sorted(self.people)}, ensure_ascii=False), encoding="utf-8")
            os.replace(temporary, self.path)
        except OSError:
            pass  # sem gravar, o tutorial aparece de novo; não pode impedir a pessoa de trabalhar


def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


@dataclass(slots=True)
class Card:
    image: Image.Image
    buttons: dict[str, tuple[int, int, int, int]]


def draw_card(step: Step, index: int, total: int, k: float = 1.0, hover: str = "") -> Card:
    """O cartão do passo, já com os botões; ``buttons`` diz onde cada um ficou."""
    def u(value: float) -> int:
        return round(value * k)
    width, pad = u(CARD_W), u(24)
    head, body, small = _face("title", u(27)), _face("body", u(16)), _face("body", u(15))
    text = wrap(step.text, body, width - 2 * pad, 3)
    tips = [wrap(tip, small, width - 2 * pad - u(26), 2) for tip in step.tips]
    line, tip_line = u(22), u(21)
    height = u(ART_H) + u(18) + u(40) + u(12) + line * len(text) + u(10) + sum(tip_line * len(tip) + u(7) for tip in tips) + u(16) + u(40) + u(20)
    image = rounded(width, height, u(18), WHITE)
    draw = ImageDraw.Draw(image)
    try:
        with Image.open(brand_dir() / "tutorial" / f"{step.art}.webp") as source:
            art = source.convert("RGBA").resize((width, u(ART_H)), Image.Resampling.LANCZOS)
    except OSError:
        art = Image.new("RGBA", (width, u(ART_H)), step.color)
    art.putalpha(image.getchannel("A").crop((0, 0, width, u(ART_H))))
    image.paste(art, (0, 0), art)
    y = u(ART_H) + u(18)
    x = pad
    tile = shell.solid_tile(step.icon, step.color, u(38))
    if tile is not None:
        image.alpha_composite(tile, (pad, y))
        x += u(38) + u(12)
    draw.text((x, y + u(20)), step.title, font=head, fill=INK, anchor="lm")
    y += u(40) + u(12)
    for row in text:
        draw.text((pad, y), row, font=body, fill=INK)
        y += line
    y += u(10)
    for tip in tips:
        mark = icon_image("certo", step.color, u(17))
        if mark is not None:
            image.alpha_composite(mark, (pad, y + u(2)))
        for row in tip:
            draw.text((pad + u(26), y), row, font=small, fill=MUTED)
            y += tip_line
        y += u(7)
    y += u(16)
    buttons: dict[str, tuple[int, int, int, int]] = {}
    last = index == total - 1

    def button(name: str, label: str, right: int, *, primary: bool = False) -> int:
        face = _face("body", u(16))
        room = round(face.getlength(label)) + u(36 if primary else 26)
        left = right - room
        fill = (*_rgb("#1F3CE0" if hover == name else shell.LOGO_BLUE), 255) if primary else (*_rgb("#D9E0FF" if hover == name else "#EAEEFF"), 255)
        image.alpha_composite(rounded(room, u(40), u(10), fill), (left, y))
        draw.text((left + room / 2, y + u(20)), label, font=face, fill="#FFFFFF" if primary else shell.LOGO_BLUE, anchor="mm")
        buttons[name] = (left, y, right, y + u(40))
        return left - u(8)
    edge = button("next", "Começar a usar" if last else "Próximo", width - pad, primary=True)
    if index:
        button("back", "Voltar", edge)
    if not last:
        face = _face("body", u(15))
        draw.text((pad, y + u(20)), "Pular", font=face, fill=INK if hover == "skip" else MUTED, anchor="lm")
        buttons["skip"] = (pad - u(8), y, pad + round(face.getlength("Pular")) + u(8), y + u(40))
        dots_x = pad + round(face.getlength("Pular")) + u(20)
    else:
        dots_x = pad
    for dot in range(total):
        wide = u(16) if dot == index else u(6)
        draw.rounded_rectangle((dots_x, y + u(17), dots_x + wide, y + u(23)), u(3), fill=step.color if dot == index else "#CBD5EA")
        dots_x += wide + u(4)
    return Card(image, buttons)


def place_card(card: tuple[int, int], window: tuple[int, int], target: tuple[int, int, int, int] | None, gap: int = 26) -> tuple[int, int]:
    """Onde o cartão fica: ao lado da aba do menu, embaixo dos botões de cima, ou no meio."""
    (cw, ch), (ww, wh) = card, window
    if target is None:
        return max(0, (ww - cw) // 2), max(0, (wh - ch) // 2)
    left, top, right, bottom = target
    if right + gap + cw <= ww - 8 and left < ww / 3:
        return right + gap, min(max(12, (top + bottom) // 2 - ch // 2), max(12, wh - ch - 12))
    return min(max(12, (left + right) // 2 - cw // 2), max(12, ww - cw - 12)), min(bottom + gap, max(12, wh - ch - 12))


class Tutorial:
    """A camada por cima da janela: fundo escurecido, a aba da vez acesa e o cartão ao lado."""

    def __init__(self, app: tk.Tk, steps: list[Step], find: Callable[[str], tk.Misc | None], done: Callable[[], None]) -> None:
        self.app, self.steps, self.find, self.done = app, steps, find, done
        self.index, self.hover, self.closed = 0, "", False
        self.k = min(1.7, max(1.0, app.winfo_fpixels("1i") / 96))
        self.size = (0, 0)
        self.card: Card | None = None
        self.corner = (0, 0)
        self._again = None
        self.canvas = tk.Canvas(app, highlightthickness=0, bd=0, bg=shell.NAVY, takefocus=1)
        self.canvas._sr_theme_keep = True
        # Sem a janela principal na lista, os atalhos do programa não funcionam por baixo do tutorial.
        self.canvas.bindtags((str(self.canvas), "Canvas"))
        for keys, action in ((("<Right>", "<Return>", "<space>", "<Down>"), self.next), (("<Left>", "<Up>", "<BackSpace>"), self.back), (("<Escape>",), self.close)):
            for key in keys:
                self.canvas.bind(key, lambda _event, run=action: self._press(run))
        self.canvas.bind("<Motion>", self._move)
        self.canvas.bind("<Button-1>", self._click)
        self._bound = app.bind("<Configure>", self._resized, add="+")
        self._take()

    # ---- Fundo -------------------------------------------------------------------
    def _take(self) -> None:
        """Fotografa a janela e cobre com ela mesma, mais escura."""
        self._again = None
        if self.closed:
            return
        try:
            self.canvas.place_forget()
            self.app.update_idletasks()
            self.app.update()
            width, height = self.app.winfo_width(), self.app.winfo_height()
            x, y = self.app.winfo_rootx(), self.app.winfo_rooty()
            try:
                options = {"all_screens": True} if os.name == "nt" else {}
                self.clear = ImageGrab.grab((x, y, x + width, y + height), **options).convert("RGB")
                if self.clear.size != (width, height):
                    self.clear = self.clear.resize((width, height))
            except (OSError, ValueError):  # sem a foto, o fundo fica liso e o cartão explica do mesmo jeito
                self.clear = None
            self.size = (width, height)
            self.dark = Image.new("RGB", self.size, SHADE) if self.clear is None else Image.blend(self.clear, Image.new("RGB", self.size, SHADE), .66)
            self.canvas.place(x=0, y=0, width=width, height=height)
            tk.Misc.lift(self.canvas)
            self._photo_back = ImageTk.PhotoImage(self.dark, master=self.app)
            self.canvas.delete("all")
            self.canvas.create_image(0, 0, image=self._photo_back, anchor="nw")
            self.light_item = self.canvas.create_image(0, 0, anchor="nw")
            self.card_item = self.canvas.create_image(0, 0, anchor="nw")
            self.canvas.focus_set()
            try:
                self.canvas.grab_set()
            except tk.TclError:
                pass
            self.show()
        except tk.TclError:
            self.closed = True

    def _resized(self, event) -> None:
        if self.closed or event.widget is not self.app or (event.width, event.height) == self.size:
            return
        if self._again is not None:
            self.app.after_cancel(self._again)
        self._again = self.app.after(220, self._take)

    def _spot(self, step: Step) -> tuple[int, int, int, int] | None:
        widget = self.find(step.target) if step.target else None
        try:
            if widget is None or not widget.winfo_ismapped():
                return None
            x, y = widget.winfo_rootx() - self.app.winfo_rootx(), widget.winfo_rooty() - self.app.winfo_rooty()
            return x, y, x + widget.winfo_width(), y + widget.winfo_height()
        except tk.TclError:
            return None

    # ---- Passo --------------------------------------------------------------------
    @property
    def step(self) -> Step:
        return self.steps[self.index]

    def show(self) -> None:
        step, spot = self.step, self._spot(self.step)
        self.card = draw_card(step, self.index, len(self.steps), self.k, self.hover)
        self.corner = place_card(self.card.image.size, self.size, spot, round(26 * self.k))
        self._light(spot, shell._mix(step.color, "#FFFFFF", .3))  # mais clara: o menu é azul-escuro
        self._put_card()

    def _light(self, spot, color: str) -> None:
        """A aba da vez aparece acesa, com uma moldura na cor dela e uma setinha até o cartão."""
        if spot is None:
            self.canvas.itemconfigure(self.light_item, state="hidden")
            return
        edge, reach = 5, round(26 * self.k)
        left, top = max(0, spot[0] - edge), max(0, spot[1] - edge)
        right, bottom = min(self.size[0], spot[2] + edge), min(self.size[1], spot[3] + edge)
        beside = self.corner[0] >= right
        area = (left, top, min(self.size[0], right + (reach if beside else 0)), min(self.size[1], bottom + (0 if beside else reach)))
        piece = self.dark.crop(area).convert("RGBA")
        width, height = right - left, bottom - top
        inside = (self.clear or self.dark).crop((left, top, right, bottom)).convert("RGBA")
        inside.putalpha(rounded(width, height, 12, WHITE).getchannel("A"))
        piece.alpha_composite(inside)
        big = Image.new("RGBA", (piece.width * 3, piece.height * 3), (*_rgb(color), 0))
        pen = ImageDraw.Draw(big)
        pen.rounded_rectangle((3, 3, width * 3 - 4, height * 3 - 4), 36, outline=(*_rgb(color), 255), width=9)
        half = round(9 * self.k) * 3
        if beside:
            middle = height * 3 // 2
            pen.polygon(((width * 3 + 6, middle), (piece.width * 3, middle - half), (piece.width * 3, middle + half)), fill=WHITE)
        else:
            middle = width * 3 // 2
            pen.polygon(((middle, height * 3 + 6), (middle - half, piece.height * 3), (middle + half, piece.height * 3)), fill=WHITE)
        piece.alpha_composite(big.resize(piece.size, Image.Resampling.LANCZOS))
        self._photo_light = ImageTk.PhotoImage(piece.convert("RGB"), master=self.app)
        self.canvas.itemconfigure(self.light_item, image=self._photo_light, state="normal")
        self.canvas.coords(self.light_item, left, top)

    def _put_card(self) -> None:
        x, y = self.corner
        under = self.dark.crop((x, y, x + self.card.image.width, y + self.card.image.height)).convert("RGBA")
        self._photo_card = ImageTk.PhotoImage(Image.alpha_composite(under, self.card.image).convert("RGB"), master=self.app)
        self.canvas.itemconfigure(self.card_item, image=self._photo_card)
        self.canvas.coords(self.card_item, x, y)

    def _button_at(self, x: int, y: int) -> str:
        if self.card is None:
            return ""
        x, y = x - self.corner[0], y - self.corner[1]
        return next((name for name, (left, top, right, bottom) in self.card.buttons.items() if left <= x < right and top <= y < bottom), "")

    def _move(self, event) -> None:
        name = self._button_at(event.x, event.y)
        if name != self.hover:
            self.hover = name
            self.canvas.configure(cursor="hand2" if name else "")
            self.card = draw_card(self.step, self.index, len(self.steps), self.k, name)
            self._put_card()

    def _click(self, event) -> str:
        self.canvas.focus_set()
        action = {"next": self.next, "back": self.back, "skip": self.close}.get(self._button_at(event.x, event.y))
        return self._press(action) if action else "break"

    @staticmethod
    def _press(run: Callable[[], None]) -> str:
        run()
        return "break"

    def next(self) -> None:
        if self.index + 1 >= len(self.steps):
            self.close()
            return
        self.index += 1
        self.show()

    def back(self) -> None:
        if self.index:
            self.index -= 1
            self.show()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            if self._again is not None:
                self.app.after_cancel(self._again)
            self.canvas.grab_release()
            self.canvas.destroy()
            self.app.focus_set()
        except tk.TclError:
            pass
        self.done()


__all__ = ["STEPS", "SeenTutorial", "Step", "Tutorial", "draw_card", "place_card", "steps_for"]
