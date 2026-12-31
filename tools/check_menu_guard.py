#!/usr/bin/env python3
"""No Windows: troca de tela com o menu do botão direito aberto. ``--sem`` faz como antes, para provar o defeito."""
from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def main() -> int:
    from srstudio.app import menu_guard, tk_safe
    tk_safe.install()
    root, done, bare = tk.Tk(), [], "--sem" in sys.argv
    root.geometry("500x400+20+20")

    def show(number: int) -> None:
        page = tk.Frame(root)
        page.pack(fill="both", expand=True)
        menu = tk.Menu(page, tearoff=False)
        inner = tk.Menu(menu, tearoff=False)
        for index in range(8):
            menu.add_command(label=f"Opção {index}")
            inner.add_command(label=f"Dentro {index}")
        menu.add_cascade(label="Mais", menu=inner)

        def change() -> None:
            if not bare and menu_guard.after_menu(root, change):
                done.append("fechou o menu")
                return
            page.destroy()
            root.update_idletasks()
            root.after(60, lambda: show(number + 1) if number < 25 else root.destroy())
        root.after(250, change)
        root.update()
        menu.tk_popup(root.winfo_rootx() + 40, root.winfo_rooty() + 40)
    root.after(200, lambda: show(1))
    root.after(90000, root.destroy)
    root.mainloop()
    print("terminou", len(done), "menus fechados")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
