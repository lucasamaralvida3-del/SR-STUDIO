from __future__ import annotations

import copy
import heapq
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk, font as tkfont

from srstudio import __distribution_version__, __release_label__
from srstudio.app.background import run_background
from srstudio.app.tk_safe import idle_once
from srstudio.app.design import COLORS, FONT
from srstudio.app import responsive_posters as responsive
from srstudio.diagnostics.error_log import explain, note_error
from srstudio.posters import printing
from srstudio.posters.preflight import PosterBatchPreflight, PosterPreflightReport


TABLE_COLUMNS = ("code", "name", "price1", "price2", "quantity", "unit", "limit", "check")
TABLE_MIN_WIDTHS = {
    "code": 58,
    "name": 138,
    "price1": 82,
    "price2": 78,
    "quantity": 72,
    "unit": 62,
    "limit": 58,
    "check": 64,
}
TABLE_IDEAL_WIDTHS = {
    "code": 82,
    "name": 300,
    "price1": 106,
    "price2": 122,
    "quantity": 122,
    "unit": 74,
    "limit": 84,
    "check": 96,
}


def cartazes_table_headers(is_wholesale: bool = False) -> dict[str, str]:
    """Human-readable headings for the professional poster queue."""

    if is_wholesale:
        return {
            "code": "Código",
            "name": "Produto",
            "price1": "Varejo",
            "price2": "Atacado",
            "quantity": "Quantidade",
            "unit": "Entrada",
            "limit": "Limite",
            "status": "Histórico",
            "print": "Imprimir",
            "print_state": "Impressão",
            "copies": "Cópias",
            "sector": "Setor",
            "check": "Status",
        }
    return {
        "code": "Código",
        "name": "Produto",
        "price1": "Promoção",
        "price2": "Clube",
        "quantity": "Modo",
        "unit": "Entrada",
        "limit": "Limite",
        "check": "Status",
    }


def cartazes_table_widths(available: int) -> dict[str, int]:
    """Fit all queue columns to the available pane while keeping readable minimums.

    The responsive workspace normally provides at least the sum of the minimums. If a
    window is made even narrower, the existing horizontal scrollbar remains the safe
    fallback instead of hiding a column entirely.
    """

    minimum_total = sum(TABLE_MIN_WIDTHS.values())
    target = max(minimum_total, int(available or 0))
    ideal_extra = sum(TABLE_IDEAL_WIDTHS[key] - TABLE_MIN_WIDTHS[key] for key in TABLE_COLUMNS)
    available_extra = max(0, target - minimum_total)
    factor = min(1.0, available_extra / ideal_extra) if ideal_extra else 0.0

    widths = {
        key: TABLE_MIN_WIDTHS[key]
        + int(round((TABLE_IDEAL_WIDTHS[key] - TABLE_MIN_WIDTHS[key]) * factor))
        for key in TABLE_COLUMNS
    }
    used = sum(widths.values())
    remainder = target - used
    if remainder:
        # Product absorbs residual pixels first because descriptions benefit most from space.
        widths["name"] += remainder
    return widths


def cartazes_generation_gate(critical: int, warnings: int, allow_errors: bool) -> str:
    """Return the final-print policy without coupling the decision to Tk dialogs."""

    if int(critical) > 0:
        return "confirm_errors" if allow_errors else "block"
    if int(warnings) > 0:
        return "confirm_warnings"
    return "proceed"


_THIN, _WIDE = frozenset("iljtfrIJ.,:;|!'()[] -"), frozenset("MW@%mw⚠⛔")


def _widest(font, texts) -> int:
    """Largura do maior texto. Medir é caro: com 300 produtos eram 15 mil medidas e a tela parava; aqui só os cinco candidatos são medidos."""
    def guess(text: str) -> float:
        return sum(.35 if char in _THIN else 1.0 if char in _WIDE else .7 if char.isupper() else .6 for char in text)
    return max((font.measure(text) for text in heapq.nlargest(5, {str(text) for text in texts}, key=guess)), default=0)


class _CartazesProViewMixin:
    """Professional final gate layered on top of the existing poster workflow.

    The current SR pipeline already imports, validates commercial data and pre-renders
    official PPTX posters in the background. This mixin adds the missing final-batch
    gate, non-blocking PDF assembly and an auditable sidecar manifest without touching
    Encartes Studio.
    """

    def _build(self) -> None:
        super()._build()
        self._cartazes_preflight = PosterBatchPreflight()
        self._cartazes_generation_active = False
        self._cartazes_allow_errors_var = tk.BooleanVar(master=self, value=False)
        footer = getattr(self, "_poster_footer", None)
        if footer is not None:
            self._cartazes_preflight_button = ttk.Button(
                footer,
                text="✓ Pré-validar lote",
                style="Ghost.TButton",
                command=self._show_batch_preflight,
            )
            self._cartazes_preflight_button.pack(side="right", padx=6, pady=9)
            self._cartazes_allow_errors_check = ttk.Checkbutton(
                footer,
                text="Gerar cartazes com erro?",
                variable=self._cartazes_allow_errors_var,
            )
            self._cartazes_allow_errors_check.pack(side="right", padx=(10, 4), pady=9)
        idle_once(self, self._fit_table_columns)

    def _ensure_extra_columns(self) -> None:
        super()._ensure_extra_columns()
        headers = cartazes_table_headers(bool(self.is_wholesale))
        self.tree.configure(show="headings")
        for column in self.tree["columns"]:
            if column in headers:
                self.tree.heading(column, text=headers[column], anchor="center")
        if self.is_wholesale:
            self.tree.heading("print", command=self._toggle_visible_print_selection)

    def _fit_table_columns(self) -> None:
        left = getattr(self, "_responsive_left", None)
        if left is None or not self.tree.winfo_exists():
            return
        if self.is_wholesale:
            self._fit_wholesale_columns()
            return
        available = max(sum(TABLE_MIN_WIDTHS.values()), left.winfo_width() - 30)
        widths = cartazes_table_widths(available)
        for column in TABLE_COLUMNS:
            if column not in self.tree["columns"]:
                continue
            anchor = "w" if column == "name" else "center"
            self.tree.column(
                column,
                width=widths[column],
                minwidth=TABLE_MIN_WIDTHS[column],
                anchor=anchor,
                stretch=False,
            )

    def _fit_wholesale_columns(self):
        # Tk resets headings/widths when a later mixin changes the column list.
        # Measure the final columns in the actual active Treeview font.
        headers = cartazes_table_headers(True)
        style = ttk.Style(self.tree)
        name = self.tree.cget("style") or "Treeview"
        def resolve_font(style_name, fallback):
            spec = style.lookup(style_name, "font") or fallback
            try:
                return tkfont.nametofont(spec, root=self.tree)
            except (tk.TclError, TypeError):
                return tkfont.Font(root=self.tree, font=spec)
        body_font = resolve_font(name, "TkDefaultFont")
        header_font = resolve_font(name + ".Heading", "TkHeadingFont")
        columns = tuple(self.tree["columns"])
        shown = [self.tree.item(row, "values") for row in self.tree.get_children("")]
        cells = list(zip(*shown, strict=False)) if shown else []  # uma lista por coluna
        minimums = {"code": 76, "name": 240, "price1": 85, "price2": 85,
                    "quantity": 88, "unit": 65, "limit": 60, "status": 90,
                    "print": 76, "print_state": 90, "copies": 65, "sector": 100, "check": 80}
        widths = {}
        for place, column in enumerate(columns):
            heading = self.tree.heading(column, "text") or headers.get(column, column)
            if not self.tree.heading(column, "text"):
                self.tree.heading(column, text=heading)
            widest = _widest(body_font, cells[place] if place < len(cells) else ())
            widths[column] = max(minimums.get(column, 70), header_font.measure(heading + " ▲") + 18, widest + 22)
        available = max(0, self.tree.winfo_width() - 4)
        widths["name"] += max(0, available - sum(widths.values()))
        for column, width in widths.items():
            # No compression below the measured text. Horizontal scrolling remains
            # available when a screen physically cannot fit the full table.
            self.tree.column(column, width=width, minwidth=width, stretch=False,
                             anchor="w" if column == "name" else "center")
        self.tree.heading("print", command=self._toggle_visible_print_selection)

    def _batch_products_for_preflight(self):
        products = list(self._selected_products())
        if products or self.is_wholesale:
            return products
        queue_products = getattr(self, "_queue_products", None)
        return list(queue_products()) if callable(queue_products) else []

    def _show_batch_preflight(self) -> None:
        if getattr(self, "_cartazes_generation_active", False):
            self._notify("A geração final já está em andamento.", "warning")
            return
        products = self._batch_products_for_preflight()
        if not products:
            messagebox.showinfo("Pré-validação", "Nenhum cartaz disponível para validar.", parent=self)
            return
        report = self._cartazes_preflight.evaluate(products, self.kind)
        self._open_preflight_dialog(report)

    def _open_preflight_dialog(self, report: PosterPreflightReport) -> None:
        window = tk.Toplevel(self)
        window.title("SR Studio · Pré-validação do lote")
        window.geometry("1040x600")
        window.minsize(820, 480)
        window.transient(self.winfo_toplevel())
        window.configure(bg=COLORS.bg)

        header = tk.Frame(window, bg=COLORS.bg)
        header.pack(fill="x", padx=20, pady=(18, 10))
        status = "PRONTO PARA IMPRESSÃO" if report.ready else "CORREÇÃO NECESSÁRIA"
        status_color = "#16803A" if report.ready else "#B42318"
        tk.Label(
            header,
            text="Pré-validação profissional",
            bg=COLORS.bg,
            fg=COLORS.text,
            font=(FONT["family"], 18, "bold"),
        ).pack(side="left")
        tk.Label(
            header,
            text=status,
            bg=status_color,
            fg="white",
            padx=10,
            pady=5,
            font=(FONT["family"], 8, "bold"),
        ).pack(side="right")

        summary = tk.Frame(window, bg=COLORS.surface, highlightbackground=COLORS.border, highlightthickness=1)
        summary.pack(fill="x", padx=20, pady=(0, 10))
        models = " · ".join(f"{count}× {label}" for label, count in report.model_summary.items()) or "—"
        tk.Label(
            summary,
            text=(
                f"{report.products} cartaz(es) · {report.critical} crítico(s) · "
                f"{report.warnings} atenção · {report.information} informativo(s)\n"
                f"Modelos automáticos: {models}"
            ),
            bg=COLORS.surface,
            fg=COLORS.text,
            justify="left",
            anchor="w",
            font=(FONT["family"], 9),
            padx=12,
            pady=10,
        ).pack(fill="x")

        shell = tk.Frame(window, bg=COLORS.surface, highlightbackground=COLORS.border, highlightthickness=1)
        shell.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        columns = ("severity", "code", "product", "message")
        tree = ttk.Treeview(shell, columns=columns, show="headings", selectmode="browse")
        for key, title, width in (
            ("severity", "Nível", 90),
            ("code", "Regra", 170),
            ("product", "Produto", 270),
            ("message", "Diagnóstico", 490),
        ):
            tree.heading(key, text=title)
            tree.column(key, width=width, minwidth=70, anchor="w", stretch=key == "message")
        scroll = ttk.Scrollbar(shell, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        scroll.pack(side="right", fill="y", padx=(0, 10), pady=10)
        tree.tag_configure("CRÍTICO", foreground="#B42318")
        tree.tag_configure("ATENÇÃO", foreground="#9A6700")
        tree.tag_configure("INFO", foreground=COLORS.text_muted)
        for index, issue in enumerate(report.issues, start=1):
            tree.insert(
                "",
                "end",
                iid=f"issue-{index}",
                values=(issue.severity, issue.code, issue.product, issue.message),
                tags=(issue.severity,),
            )
        if not report.issues:
            tree.insert("", "end", values=("OK", "SEM_ERROS", "—", "Nenhuma inconsistência encontrada no lote."))

        footer = tk.Frame(window, bg=COLORS.bg)
        footer.pack(fill="x", padx=20, pady=(0, 18))
        allow_errors = bool(getattr(self, "_cartazes_allow_errors_var", tk.BooleanVar(value=False)).get())
        guidance = (
            "Exceção ativada: erros críticos ainda exigirão confirmação antes do PDF e serão registrados na auditoria."
            if allow_errors
            else "Erros críticos bloqueiam a geração final. Marque ‘Gerar cartazes com erro?’ apenas para uma exceção consciente."
        )
        tk.Label(
            footer,
            text=guidance,
            bg=COLORS.bg,
            fg=COLORS.text_muted,
            font=(FONT["family"], 8),
        ).pack(side="left")
        ttk.Button(footer, text="Fechar", style="Primary.TButton", command=window.destroy).pack(side="right")

    def _set_final_generation_busy(self, busy: bool) -> None:
        self._cartazes_generation_active = busy
        footer = getattr(self, "_poster_footer", None)
        if footer is None:
            return
        for child in footer.winfo_children():
            if isinstance(child, (ttk.Button, ttk.Checkbutton)):
                try:
                    child.state(["disabled"] if busy else ["!disabled"])
                except tk.TclError:
                    pass

    def _generate_pdf(self) -> None:
        if getattr(self, "_cartazes_generation_active", False):
            self._notify("O PDF final já está sendo montado.", "warning")
            return
        products = self._batch_products_for_preflight()
        if not products:
            messagebox.showinfo("Cartazes", "Nenhum produto selecionado para gerar.", parent=self)
            return

        # Commit an open inline edit before the gate reads the batch.
        close_editor = getattr(self, "_close_cell_editor", None)
        if callable(close_editor):
            close_editor(commit=True)
            if getattr(self, "_cell_editor", None) is not None:
                return  # o valor da célula não foi aceito: corrige antes de ir para o papel

        report = self._cartazes_preflight.evaluate(products, self.kind)
        allow_errors = bool(self._cartazes_allow_errors_var.get())
        gate = cartazes_generation_gate(report.critical, report.warnings, allow_errors)
        forced_with_errors = False

        if gate == "block":
            self.status_label.configure(
                text=f"Geração bloqueada · {report.critical} erro(s) crítico(s) no preflight."
            )
            self._open_preflight_dialog(report)
            return
        if gate == "confirm_errors":
            proceed = messagebox.askyesno(
                "Gerar cartazes com erro?",
                (
                    f"O lote contém {report.critical} erro(s) crítico(s) e {report.warnings} alerta(s).\n\n"
                    "Você ativou a exceção ‘Gerar cartazes com erro?’.\n"
                    "O PDF poderá conter dados incorretos e será marcado na auditoria como GERADO COM ERROS.\n\n"
                    "Deseja realmente continuar?"
                ),
                parent=self,
            )
            if not proceed:
                self._open_preflight_dialog(report)
                return
            forced_with_errors = True
        elif gate == "confirm_warnings":
            proceed = messagebox.askyesno(
                "Pré-validação concluída",
                (
                    f"O lote não possui erros críticos, mas contém {report.warnings} alerta(s).\n\n"
                    "Deseja continuar e montar o PDF final?"
                ),
                parent=self,
            )
            if not proceed:
                self._open_preflight_dialog(report)
                return

        request = getattr(self, "_pdf_request", None)
        self._pdf_request = None
        if request is not None:
            path = str(request["target"])  # "Imprimir": vai direto, sem perguntar onde salvar
        else:
            default = "Cartazes_Atacado.pdf" if self.is_wholesale else "Cartazes_Promocao.pdf"
            path = filedialog.asksaveasfilename(
                parent=self,
                initialfile=default,
                defaultextension=".pdf",
                filetypes=[("PDF para impressão", "*.pdf")],
                **self._pdf_folder(),
            )
        if not path:
            return

        target = Path(path)
        batch_key = self._batch_key(products)
        campaign = self._campaign_override()
        template = self._current_template()
        staging_applicable = bool(self._staging_is_applicable())
        staging_service = self._ensure_staging() if staging_applicable else None
        render_service = self.service
        # Uma foto do lote: mexer na tabela enquanto o PDF é montado não muda o que vai para o papel nem o registro dele.
        products = [copy.deepcopy(product) for product in products]
        snapshot = list(products)
        if self.is_wholesale:
            # Cada cartaz sai na quantidade de cópias escolhida na fila.
            from srstudio.posters.wholesale_management import copies
            snapshot = [product for product in products for _ in range(copies(product))]

        self._set_final_generation_busy(True)
        if forced_with_errors:
            self.status_label.configure(text="Montando PDF COM ERROS autorizados · a exceção será auditada.")
        else:
            self.status_label.configure(text="Montando PDF final em segundo plano · o SR Studio continua disponível.")
        if hasattr(self, "set_render_progress"):
            stage_text = "preflight com erros autorizado" if forced_with_errors else "preflight aprovado"
            self.set_render_progress(8, f"{stage_text} · {len(snapshot)} cartaz(es) · montando PDF")

        def work():
            warnings: list[str] = []
            if staging_applicable and staging_service is not None:
                output = Path(staging_service.promote_pdf(snapshot, self.kind, target, campaign))
                generated = len(snapshot)
                skipped = 0
            else:
                result = render_service.generate_pdf(snapshot, template, target, campaign)
                output = target
                generated = int(result.generated)
                skipped = int(result.skipped)
                warnings = list(result.warnings)
            audit = self._write_pdf_audit(
                output,
                snapshot,
                template,
                campaign,
                report,
                generated,
                skipped,
                warnings,
                forced_with_errors,
            )
            return output, generated, skipped, warnings, audit

        def done(result) -> None:
            output, generated, skipped, warnings, audit = result
            if self.is_wholesale and output.is_file() and generated == len(snapshot):
                # "Imprimir" e o histórico de impressões dependem deste registro.
                self._remember_wholesale_pdf(products, output)
            self._finish_final_generation(output, generated, skipped, warnings, audit, report, forced_with_errors)
            if output.is_file():
                self._last_pdf_key = batch_key
                if request is not None and generated:
                    request["then"](output)

        run_background(self, work, done, self._finish_final_generation_error, name="sr-cartazes-final-pdf")

    def _generate_pngs(self) -> None:
        """PNGs fora da janela: com a fila cheia, a tela congelava até o último cartaz."""
        if getattr(self, "_cartazes_generation_active", False):
            self._notify("Aguarde a geração atual terminar.", "warning")
            return
        products = list(self._selected_products())
        if not products:
            messagebox.showinfo("Cartazes", "Nenhum produto selecionado para gerar.", parent=self)
            return
        directory = filedialog.askdirectory(parent=self, title="Pasta para os cartazes PNG")
        if not directory:
            return
        target = Path(directory)
        campaign, template, service = self._campaign_override(), self._current_template(), self.service
        staging = self._ensure_staging() if self._staging_is_applicable() else None
        self._set_final_generation_busy(True)
        self.status_label.configure(text=f"Gerando {len(products)} PNG(s) em segundo plano...")

        def work(progress) -> int:
            if staging is None:
                return int(service.generate_pngs(products, template, directory, campaign).generated)
            target.mkdir(parents=True, exist_ok=True)
            for index, product in enumerate(products, start=1):
                source = staging.ready_artifact(product, self.kind, campaign)
                if source is None:
                    artifact = staging.stage_one(product, self.kind, campaign)
                    if not artifact.valid:
                        raise RuntimeError(f"{product.name}: {artifact.error}")
                    source = artifact.path
                name = re.sub(r"[^A-Za-z0-9À-ÿ _.-]+", "", product.name).strip()[:70] or f"cartaz_{index}"
                shutil.copy2(source, target / f"{index:03d}_{name}.png")
                progress(index)
            return len(products)

        def done(count: int) -> None:
            self._set_final_generation_busy(False)
            self.status_label.configure(text=f"{count} PNG(s) prontos em {target.name}.")
            self._notify(f"{count} cartaz(es) PNG prontos.", "success")

        def failed(error: Exception) -> None:
            self._set_final_generation_busy(False)
            self.status_label.configure(text="Falha ao gerar os PNGs.")
            messagebox.showerror("Gerar PNGs", explain("Cartazes", error), parent=self)

        run_background(self, work, done, failed, name="sr-cartazes-png",
                       progress=lambda index: self.status_label.configure(text=f"Gerando PNG {index} de {len(products)}..."))

    def _pdf_folder(self) -> dict[str, str]:
        """A pasta escolhida em Configurações, se ela ainda existir."""
        folder = str(getattr(getattr(self.winfo_toplevel(), "_ui_theme_settings", None), "pdf_folder", "") or "")
        return {"initialdir": folder} if folder and Path(folder).is_dir() else {}

    def _data_dir(self) -> Path:
        return Path(getattr(self.winfo_toplevel(), "data_dir", None) or Path.home() / ".srstudio5")

    def _batch_key(self, products) -> str:
        """Identifica o lote: se nada mudou desde o último PDF, o "Imprimir" usa o mesmo arquivo."""
        from srstudio.posters.wholesale_management import copies

        template = self._current_template()
        rows = [
            [product.id, product.code, product.quantity, product.campaign, product.name, str(product.price), str(product.app_price), str(product.retail_price),
             str(product.wholesale_price), product.unit, product.cpf_limit, product.validity,
             str(product.metadata.get("promotion_type")), copies(product) if self.is_wholesale else 1]
            for product in products
        ]
        return json.dumps([self.kind.value, str(getattr(template, "id", "")), self._campaign_override(), rows],
                          ensure_ascii=False, sort_keys=True, default=str)

    def _print_now(self, choose: bool = False) -> None:
        """Manda as plaquinhas selecionadas direto para a impressora (``choose`` abre a janela do Windows antes)."""
        if not printing.available():
            messagebox.showinfo("Imprimir", "A impressão direta funciona no Windows.", parent=self)
            return
        if not choose and not self.is_wholesale:
            self._open_print_window()
            return
        data_dir = self._data_dir()
        try:
            saved = printing.load_choice(data_dir)
            if choose:
                owner = int(self.winfo_toplevel().wm_frame(), 16)
                try:
                    start = printing.resolve(saved)  # já vem marcada a da última vez (ou a padrão)
                except printing.PrintingError:
                    start = saved
                chosen = printing.choose_printer(owner, start)
                if chosen is None:
                    return
                printing.save_choice(data_dir, chosen)
            else:
                chosen = printing.resolve(saved)
        except printing.PrintingError as exc:
            messagebox.showerror("Imprimir", explain("Cartazes", exc), parent=self)
            return
        self._print_with(chosen)

    def _open_print_window(self) -> None:
        """Promoções: a pessoa clica na folha (A4 ou A5) e confirma antes de imprimir (Beta 1.52)."""
        from srstudio.app.print_window import PrintWindow
        from srstudio.diagnostics.day_panel import plural

        if getattr(self, "_cartazes_generation_active", False):
            return
        amount = len(self._batch_products_for_preflight())
        if not amount:
            messagebox.showinfo("Imprimir", "Selecione as plaquinhas que vão para a impressora.", parent=self)
            return
        PrintWindow(self, self._data_dir(), plural(amount, "plaquinha", "plaquinhas"), self._print_with)

    def _print_with(self, chosen) -> None:
        products = self._batch_products_for_preflight()
        if not products:
            messagebox.showinfo("Imprimir", "Selecione as plaquinhas que vão para a impressora.", parent=self)
            return
        last = getattr(self, "_last_pdf", None)
        if last is not None and Path(last).is_file() and getattr(self, "_last_pdf_key", None) == self._batch_key(products):
            self._send_to_printer(Path(last), chosen)
            return
        name = "Plaquinhas_Atacado.pdf" if self.is_wholesale else "Plaquinhas_Promocao.pdf"
        target = self._data_dir() / "impressao" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        self._pdf_request = {"target": target, "then": lambda output: self._send_to_printer(output, chosen)}
        try:
            self._generate_pdf()  # passa pela mesma conferência do "Gerar PDF"
        finally:
            self._pdf_request = None

    def _send_to_printer(self, pdf: Path, choice) -> None:
        self.status_label.configure(text=f"Enviando para {choice.where}...")
        if hasattr(self, "set_render_progress"):
            self.set_render_progress(5, f"enviando para {choice.printer}")

        def progress(step: tuple[int, int]) -> None:
            sent, total = step
            if hasattr(self, "set_render_progress"):
                self.set_render_progress(max(5, round(sent * 100 / max(1, total))),
                                         f"{sent} de {total} folha(s) para {choice.printer}")

        def work(tell):  # fora da janela: o andamento volta por ``tell``, porque o Tk só aceita a thread dele
            return printing.print_pdf(pdf, choice, title=pdf.stem.replace("_", " "),
                                      on_page=lambda sent, total: tell((sent, total)))

        def done(sent: int) -> None:
            self.status_label.configure(text=f"{sent} folha(s) enviada(s) para {choice.where}.")
            self._notify(f"{sent} folha(s) enviada(s) para {choice.where}.", "success")
            confirm = getattr(self, "_confirm_wholesale_print", None)
            if self.is_wholesale and confirm is not None:
                confirm(pdf)  # o controle do Atacado continua sabendo o que foi impresso

        def failed(exc: Exception) -> None:
            self.status_label.configure(text="A impressão não foi enviada.")
            text = explain("Cartazes", exc) if isinstance(exc, printing.PrintingError) else f"Não deu para imprimir: {explain('Cartazes', exc)}"
            self._notify(text, "danger")

        run_background(self, work, done, failed, progress=progress, name="sr-imprimir-plaquinhas")

    def _write_pdf_audit(
        self,
        output: Path,
        products,
        template,
        campaign: str,
        report: PosterPreflightReport,
        generated: int,
        skipped: int,
        warnings: list[str],
        forced_with_errors: bool,
    ) -> Path:
        # Só o arquivo das plaquinhas fica na pasta escolhida; a conferência vai para a pasta do SR Studio.
        folder = self._data_dir() / "auditoria-cartazes"
        folder.mkdir(parents=True, exist_ok=True)
        audit_path = folder / f"{datetime.now():%Y-%m-%d_%H%M%S}_{output.stem}.json"
        payload = {
            "schema": "SR_CARTAZES_AUDIT_1",
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "sr_studio": {
                "distribution_version": __distribution_version__,
                "release_label": __release_label__,
            },
            "kind": self.kind.value,
            "campaign_override": campaign,
            "release_policy": {
                "forced_with_errors": bool(forced_with_errors),
                "critical_errors": int(report.critical),
                "warnings": int(report.warnings),
            },
            "template": {
                "id": str(getattr(template, "id", "")),
                "name": str(getattr(template, "name", "")),
                "source_pptx": str(getattr(template, "source_pptx", "")),
                "automatic": bool(getattr(template, "metadata", {}).get("automatic_model_detection")),
            },
            "output": str(output),
            "generated": generated,
            "skipped": skipped,
            "warnings": warnings,
            "preflight": report.to_dict(),
            "products": [
                {
                    "id": product.id,
                    "code": product.code,
                    "ean": product.ean,
                    "name": product.name,
                    "price": None if product.price is None else str(product.price),
                    "app_price": None if product.app_price is None else str(product.app_price),
                    "retail_price": None if product.retail_price is None else str(product.retail_price),
                    "wholesale_price": None if product.wholesale_price is None else str(product.wholesale_price),
                    "unit": product.unit,
                    "limit": product.cpf_limit,
                    "validity": product.validity,
                    "promotion_type": product.metadata.get("promotion_type"),
                    "render_state": product.metadata.get("render_state"),
                }
                for product in products
            ],
        }
        try:
            audit_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:  # o PDF já está pronto: sem espaço para a conferência não é motivo para dizer que falhou
            note_error("Conferência do PDF")
        return audit_path

    def _finish_final_generation(
        self,
        output: Path,
        generated: int,
        skipped: int,
        warnings: list[str],
        audit: Path,
        report: PosterPreflightReport,
        forced_with_errors: bool,
    ) -> None:
        self._set_final_generation_busy(False)
        self._last_pdf = output if output.is_file() else None
        if hasattr(self, "set_render_progress"):
            detail = "PDF pronto · COM ERROS autorizados" if forced_with_errors else "PDF final pronto"
            self.set_render_progress(100, f"{generated} cartaz(es) · {detail}")
        if forced_with_errors:
            self.status_label.configure(
                text=(
                    f"PDF gerado COM ERROS autorizados · {generated} gerado(s) · "
                    f"{skipped} ignorado(s) · auditoria salva."
                )
            )
            messagebox.showwarning(
                "Cartazes gerados com erro",
                (
                    f"O PDF foi gerado por exceção com {report.critical} erro(s) crítico(s).\n\n"
                    f"A autorização ficou registrada em {audit.name}."
                ),
                parent=self,
            )
        elif warnings:
            self.status_label.configure(
                text=f"PDF final pronto · {generated} gerado(s) · {skipped} ignorado(s) · auditoria salva."
            )
            messagebox.showwarning(
                "Cartazes gerados com avisos",
                "\n".join(warnings[:12]),
                parent=self,
            )
        else:
            self.status_label.configure(
                text=f"PDF final pronto · {generated} gerado(s) · {skipped} ignorado(s) · auditoria salva."
            )
            self._notify(
                f"PDF liberado pelo preflight · {report.products} cartaz(es) · auditoria: {audit.name}",
                "success",
            )

    def _finish_final_generation_error(self, exc: Exception) -> None:
        self._set_final_generation_busy(False)
        if hasattr(self, "set_render_progress"):
            self.set_render_progress(0, "falha na montagem final · revisar lote")
        self.status_label.configure(text="Falha ao montar o PDF final.")
        messagebox.showerror("Gerar cartazes", explain("Cartazes", exc), parent=self)


class CartazesProPromotionPosterModule(
    _CartazesProViewMixin,
    responsive.ResponsivePromotionPosterModule,
):
    pass


class CartazesProWholesalePosterModule(
    _CartazesProViewMixin,
    responsive.ResponsiveWholesalePosterModule,
):
    pass
