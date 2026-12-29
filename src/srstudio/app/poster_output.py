"""Salvar em PDF e imprimir: a saída que o Cartaz manual e as Verduras têm em comum (Beta 1.48).

A tela que usa precisa ter ``data_dir``, ``settings``, ``toast``, ``status`` e ``_set_busy(busy, texto)``.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox

from srstudio.access import note
from srstudio.app.background import run_background
from srstudio.diagnostics.day_panel import plural
from srstudio.diagnostics.error_log import explain
from srstudio.posters import made, manual, printing
from srstudio.posters.manual import ManualPoster


class PosterOutput:
    output_title = "Cartaz"
    output_words = ("cartaz", "cartazes")
    ask_sheet = False  # o Cartaz manual pergunta a folha (A4 ou A5); as Verduras imprimem direto

    def _made(self, batch: list[ManualPoster]) -> None:
        """O PDF ficou pronto."""

    def _out(self, batch: list[ManualPoster]) -> None:
        """Os cartazes saíram: PDF salvo, ou folhas na impressora."""

    def _amount(self, batch: list[ManualPoster]) -> str:
        return plural(sum(item.copies for item in batch), *self.output_words)

    def save_batch(self, batch: list[ManualPoster]) -> None:
        folder = Path(getattr(self.settings, "pdf_folder", "") or "")
        path = filedialog.asksaveasfilename(parent=self, title="Salvar cartaz", initialfile=manual.file_name(batch), defaultextension=".pdf",
                                            filetypes=[("PDF", "*.pdf")], **({"initialdir": str(folder)} if str(folder) != "." and folder.is_dir() else {}))
        if not path:
            return

        def then(pdf: Path) -> None:
            self._out(batch)
            self._say(f"{self._amount(batch)} em {pdf.name}.", "success")

        self._generate(batch, Path(path), then)

    def can_print(self) -> bool:
        if printing.available():
            return True
        messagebox.showinfo("Imprimir", "A impressão direta funciona no Windows.", parent=self)
        return False

    def print_batch(self, batch: list[ManualPoster], *, choose: bool = False) -> None:
        if self.ask_sheet and not choose:
            from srstudio.app.print_window import PrintWindow

            PrintWindow(self, self.data_dir, self._amount(batch), lambda choice: self._print_with(batch, choice), area=self.output_title)
            return
        try:
            saved = printing.load_choice(self.data_dir)
            if choose:
                try:
                    start = printing.resolve(saved)
                except printing.PrintingError:
                    start = saved
                choice = printing.choose_printer(int(self.winfo_toplevel().wm_frame(), 16), start)
                if choice is None:
                    return
                printing.save_choice(self.data_dir, choice)
            else:
                choice = printing.resolve(saved)
        except printing.PrintingError as error:
            messagebox.showerror("Imprimir", explain(self.output_title, error), parent=self)
            return
        self._print_with(batch, choice)

    def _print_with(self, batch: list[ManualPoster], choice: printing.PrinterChoice) -> None:
        folder = self.data_dir / "cartazes-manuais"
        self._generate(batch, folder / manual.file_name(batch), lambda pdf: self._send(pdf, choice, batch))

    def _generate(self, batch: list[ManualPoster], target: Path, then: Callable[[Path], None]) -> None:
        self._set_busy(True, f"Montando {self._amount(batch)}...")

        def work() -> list[str]:
            warnings = manual.make_pdf(batch, target)
            try:
                made.record(self.data_dir, target, [manual.name_of(item) for item in batch], sum(item.copies for item in batch), warnings=warnings)
            except OSError:
                pass  # sem a ficha o cartaz só não aparece na Central
            made.prune_manual(self.data_dir / "cartazes-manuais")
            return warnings

        def done(warnings: list[str]) -> None:
            self._set_busy(False)
            self._made(batch)
            if warnings:
                messagebox.showwarning("Confira o cartaz", "\n\n".join(warnings[:5]), parent=self)
            then(target)

        def failed(error: Exception) -> None:
            self._set_busy(False, "O cartaz não foi gerado.")
            messagebox.showerror(self.output_title, explain(self.output_title, error), parent=self)

        run_background(self, work, done, failed, name="sr-cartaz-manual")

    def _send(self, pdf: Path, choice, batch: list[ManualPoster]) -> None:
        self._set_busy(True, f"Enviando para {choice.where}...")

        def done(sent: int) -> None:
            self._set_busy(False)
            self._out(batch)
            note("poster_printed", f"{self.output_title}: {', '.join(manual.name_of(item) for item in batch)[:200]}")
            self._say(f"{plural(sent, 'folha enviada', 'folhas enviadas')} para {choice.where}.", "success")

        def failed(error: Exception) -> None:
            self._set_busy(False, "A impressão não foi enviada.")
            self._say(explain(self.output_title, error) if isinstance(error, printing.PrintingError) else f"Não deu para imprimir: {explain(self.output_title, error)}", "danger")

        run_background(self, lambda: printing.print_pdf(pdf, choice, title=f"{self.output_title} SR Studio"), done, failed, name="sr-imprimir-manual")

    def _say(self, text: str, tone: str) -> None:
        self.status.configure(text=text)
        if self.toast is not None:
            self.toast.show(text, tone, 4200)


__all__ = ["PosterOutput"]
