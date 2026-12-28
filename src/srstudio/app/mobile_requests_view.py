from __future__ import annotations

import json
import os
import queue
import sqlite3
import threading
import tkinter as tk
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from tkinter import font, messagebox, simpledialog, ttk

from srstudio.diagnostics.error_log import explain
from srstudio.access import note
from srstudio.app.design import COLORS, FONT
from srstudio.core.money import reais
from srstudio.mobile.cloud import CloudSync
from srstudio.mobile.printing import prepare_pdf
from srstudio.mobile.receiver import RequestReceiver, local_addresses
from srstudio.mobile.requests import DONE, PosterRequest
from srstudio.posters.report_freshness import WholesaleReportStatus, wholesale_report_status


TYPES = {"promotion": "Promoção", "club": "Clube Exclusivo", "wholesale": "Atacado"}
STATES = {
    "pending": "Pendente",
    "approved": "Aprovado",
    "rejected": "Recusado",
    "printing": "Envio a confirmar",
    "sent": "Enviado à impressão",
}
DETAILS = {
    "requester": "Solicitante", "name": "Produto", "code": "Código", "unit": "Unidade",
    "quantity": "Quantidade mínima", "campaign": "Campanha", "validity": "Validade", "limit": "Limite por CPF",
}


class MobileRequestsWindow(tk.Toplevel):
    cloud = None  # sem a fila pela internet, a tela funciona só com a rede da loja

    def __init__(
        self, parent, receiver: RequestReceiver, pdf_dir: Path, cloud: CloudSync | None = None,
        *, report_status: Callable[[], WholesaleReportStatus] | None = None,
        import_report: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.title("SR Studio · Solicitações Android")
        self.geometry("1170x700")
        self.minsize(880, 560)
        self.configure(background=COLORS.bg)
        self.font_family = next(
            (family for family in (FONT["family"], "DejaVu Sans") if family in font.families(self)),
            font.nametofont("TkDefaultFont", self).actual("family"),
        )
        self.receiver = receiver
        self.pdf_dir = pdf_dir
        self.rows: dict[str, sqlite3.Row] = {}
        self.snapshot = None
        self.working: set[str] = set()
        self.results: queue.Queue = queue.Queue()
        self.cloud = cloud
        self.report_status = report_status or (lambda: wholesale_report_status({}))

        header = tk.Frame(self, background=COLORS.sidebar, padx=22, pady=16)
        header.pack(fill="x")
        self._label(header, "Solicitações de cartazes", FONT["page_title"], bold=True,
                    background=COLORS.sidebar, foreground=COLORS.sidebar_text).grid(row=0, column=0, sticky="w")
        self.connection_status = tk.StringVar()
        self._label(header, "", FONT["body"], background=COLORS.sidebar, foreground=COLORS.sidebar_muted,
                    textvariable=self.connection_status, wraplength=680, justify="left").grid(row=1, column=0, sticky="w", pady=(5, 0))
        self.connections_button = ttk.Button(
            header, text="Conexões", command=self._toggle_connections, style="Secondary.TButton",
        )
        self.connections_button.grid(row=0, column=1, rowspan=2, sticky="e")
        header.columnconfigure(0, weight=1, minsize=400)

        self.connections = ttk.Notebook(self)
        if cloud is not None:
            self._build_cloud()
        connection = ttk.Frame(self.connections, padding=12)
        self.connections.add(connection, text=" Rede local ")
        self._build_lan(connection)

        report_card = self._panel(self)
        report_card.pack(fill="x", padx=18, pady=12)
        self.report_accent = tk.Frame(report_card, width=4, background=COLORS.warning)
        self.report_accent.pack(side="left", fill="y")
        report = tk.Frame(report_card, background=COLORS.surface, padx=14, pady=12)
        report.pack(side="left", fill="both", expand=True)
        self.report_title = tk.StringVar()
        self.report_detail = tk.StringVar()
        self._label(report, "", FONT["section"], bold=True, textvariable=self.report_title).grid(row=0, column=0, sticky="w")
        self._label(report, "", FONT["small"], foreground=COLORS.text_muted,
                    textvariable=self.report_detail, wraplength=605, justify="left").grid(row=1, column=0, sticky="w", pady=(3, 0))
        if import_report is not None:
            ttk.Button(report, text="Importar relatório 782", command=import_report,
                       style="Secondary.TButton").grid(row=0, column=1, rowspan=2, padx=(12, 0))
        report.columnconfigure(0, weight=1)

        content = tk.Frame(self, background=COLORS.bg)
        content.pack(fill="both", expand=True, padx=18)
        content.columnconfigure(0, weight=3, minsize=465, uniform="requests")
        content.columnconfigure(1, weight=2, minsize=295, uniform="requests")
        content.rowconfigure(0, weight=1)
        self._build_queue(content)
        self._build_details(content)
        self._build_actions()
        self._refresh()

    def _label(self, parent, text, size, *, bold=False, background=COLORS.surface, foreground=COLORS.text, **options):
        return tk.Label(
            parent, text=text, font=(self.font_family, size, "bold" if bold else "normal"),
            background=background, foreground=foreground, anchor="w", **options,
        )

    @staticmethod
    def _panel(parent, **padding):
        return tk.Frame(parent, background=COLORS.surface, highlightbackground=COLORS.border,
                        highlightthickness=1, **padding)

    def _toggle_connections(self) -> None:
        if self.connections.winfo_manager():
            self.connections.pack_forget()
            self.connections_button.configure(text="Conexões")
        else:
            self.connections.pack(fill="x", padx=18, pady=(12, 0), after=self.connections_button.master)
            self.connections_button.configure(text="Fechar conexões")

    def _build_lan(self, connection) -> None:
        try:
            addresses = local_addresses()
        except OSError:
            addresses = ()
        self.address = tk.StringVar(value=addresses[0] if addresses else "")
        ttk.Label(connection, text="IP do PC").grid(row=0, column=0, sticky="w")
        self.address_box = ttk.Combobox(connection, textvariable=self.address, values=addresses, width=20)
        self.address_box.grid(row=0, column=1, sticky="w", padx=8)
        self.toggle = ttk.Button(connection, command=self._toggle_receiver)
        self.toggle.grid(row=0, column=2, sticky="w")
        ttk.Label(connection, text="Conexão no Android").grid(row=1, column=0, pady=(8, 0), sticky="w")
        self.pairing = tk.StringVar()
        ttk.Entry(connection, width=54, textvariable=self.pairing, state="readonly").grid(
            row=1, column=1, columnspan=2, padx=8, pady=(8, 0), sticky="ew"
        )
        self.copy = ttk.Button(connection, text="Copiar", command=self._copy_connection)
        self.copy.grid(row=1, column=3, pady=(8, 0), sticky="w")
        connection.columnconfigure(2, weight=1)
        self._update_connection()

    def _build_queue(self, content) -> None:
        panel = self._panel(content, padx=12, pady=12)
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._label(panel, "Fila de solicitações", FONT["section"], bold=True).pack(fill="x")
        self.queue_count = tk.StringVar()
        self._label(panel, "", FONT["small"], foreground=COLORS.text_muted,
                    textvariable=self.queue_count).pack(fill="x", pady=(2, 10))
        table = ttk.Frame(panel)
        table.pack(fill="both", expand=True)

        style = ttk.Style(self)
        style.configure("Requests.Treeview", rowheight=31, font=(self.font_family, FONT["small"]),
                        background=COLORS.surface, fieldbackground=COLORS.surface, foreground=COLORS.text)
        style.map("Requests.Treeview", background=[("selected", COLORS.primary)],
                  foreground=[("selected", COLORS.text_on_primary)])
        style.configure("Requests.Treeview.Heading", font=(self.font_family, FONT["small"], "bold"),
                        background=COLORS.surface_alt, foreground=COLORS.text, relief="flat")
        columns = (
            ("date", "Recebido", 117, 95, False),
            ("product", "Produto / campanha", 190, 107, True),
            ("copies", "Qtd.", 42, 38, False),
            ("state", "Situação", 125, 110, True),
        )
        self.tree = ttk.Treeview(table, columns=[c[0] for c in columns], show="headings",
                                 selectmode="browse", style="Requests.Treeview")
        for col, title, width, minimum, stretch in columns:
            self.tree.heading(col, text=title, anchor="w" if col != "copies" else "center")
            self.tree.column(col, width=width, minwidth=minimum, stretch=stretch,
                             anchor="w" if col != "copies" else "center")
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._show_selection())

    def _build_details(self, content) -> None:
        panel = self._panel(content, padx=16, pady=12)
        panel.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._label(panel, "Detalhes do pedido", FONT["section"], bold=True).pack(fill="x")
        self.selection_info = tk.StringVar()
        self._label(panel, "", FONT["small"], foreground=COLORS.text_muted,
                    textvariable=self.selection_info).pack(fill="x", pady=(2, 10))
        self.detail = tk.Text(
            panel, width=22, height=8, wrap="word", state="disabled", padx=0, pady=4,
            font=(self.font_family, FONT["body"]), spacing1=3, spacing3=3,
            background=COLORS.surface, foreground=COLORS.text, borderwidth=0, highlightthickness=0,
        )
        detail_scroll = ttk.Scrollbar(panel, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=detail_scroll.set)
        self.detail.pack(side="left", fill="both", expand=True)
        detail_scroll.pack(side="right", fill="y")

    def _build_actions(self) -> None:
        actions = ttk.Frame(self)
        actions.pack(fill="x", padx=18, pady=12)
        self.buttons = {}
        for name, label, command in (
            ("approve", "Aprovar", self._approve),
            ("reject", "Recusar", self._reject),
            ("pdf", "Preparar PDF", self._prepare),
            ("open", "Abrir PDF", self._open_pdf),
            ("print", "Imprimir", self._print),
            ("reconcile", "Conferir envio", self._reconcile),
        ):
            style = "Primary.TButton" if name in {"approve", "print"} else "Secondary.TButton"
            button = ttk.Button(actions, text=label, command=command, style=style)
            button.pack(side="right" if name == "print" else "left", padx=(0, 8) if name != "print" else 0)
            self.buttons[name] = button
        self.clear_button = ttk.Button(actions, text="Limpar pedidos", command=self._clear, style="Ghost.TButton")
        self.clear_button.pack(side="right", padx=(0, 8))

    def _clear(self) -> None:
        """Tira os pedidos da fila. Os que ainda esperam só saem se a pessoa disser que sim."""
        rows = list(self.rows.values())
        done = sum(row["status"] in DONE for row in rows)
        waiting = sum(row["status"] in ("pending", "approved") for row in rows)
        everything = False
        if waiting and done:
            answer = messagebox.askyesnocancel(
                "Limpar pedidos",
                f"{done} já resolvido(s) e {waiting} ainda por fazer.\n\n"
                "Sim: limpar todos. Os que ainda estão por fazer são recusados.\nNão: limpar só os resolvidos.",
                parent=self, default="no",
            )
            if answer is None:
                return
            everything = answer
        elif waiting:
            if not messagebox.askyesno("Limpar pedidos", f"{waiting} pedido(s) ainda por fazer. Limpar mesmo assim?\n\nEles são recusados.", parent=self, default="no"):
                return
            everything = True
        elif not done or not messagebox.askyesno("Limpar pedidos", f"Limpar {done} pedido(s) já resolvido(s)?", parent=self):
            return
        refused = [row["id"] for row in rows if everything and row["status"] in ("pending", "approved")]
        try:
            self.receiver.store.clear(everything=everything)
        except sqlite3.Error as error:
            messagebox.showerror("Limpar pedidos", f"A fila está ocupada. Tente de novo.\n\n{explain('Pedidos do celular', error)}", parent=self)
            return
        for request_id in refused:
            self._note("poster_rejected", request_id)
        self._refresh_now()

    def _update_connection(self) -> None:
        connection = self.receiver.connection
        self.pairing.set(connection)
        if connection:
            self.address.set(connection.split(":", 1)[0])
        self.address_box.configure(state="disabled" if connection else "normal")
        self.toggle.configure(text="Parar recebimento" if connection else "Ativar recebimento")
        self.copy.configure(state="normal" if connection else "disabled")

    def _toggle_receiver(self) -> None:
        if self.receiver.server:
            self.receiver.stop()
        else:
            try:
                self.receiver.start(self.address.get().strip())
            except (OSError, ValueError) as exc:
                messagebox.showerror("Conexão Android", f"Não foi possível ativar o recebimento.\n\n{explain('Pedidos do celular', exc)}", parent=self)
        self._update_connection()

    def _copy_connection(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.pairing.get())

    def _build_cloud(self) -> None:
        frame = ttk.Frame(self.connections, padding=12)
        self.connections.add(frame, text=" Internet (HTTPS) ")
        self.cloud_status = tk.StringVar()
        self.cloud_code = tk.StringVar()
        ttk.Label(frame, textvariable=self.cloud_status).grid(row=0, column=0, columnspan=3, sticky="w")
        self.cloud_setup = ttk.Button(frame, text="Configurar PC", command=self._configure_cloud)
        self.cloud_setup.grid(row=1, column=0, sticky="w")
        self.cloud_toggle = ttk.Button(frame, command=self._toggle_cloud)
        self.cloud_toggle.grid(row=1, column=1, sticky="w", padx=8)
        self.cloud_renew = ttk.Button(frame, text="Trocar código Android", command=self._renew_cloud)
        self.cloud_renew.grid(row=1, column=2, sticky="w")
        self.cloud_failures = ttk.Button(frame, text="Ver falhas", command=self._show_cloud_failures)
        self.cloud_failures.grid(row=1, column=3, sticky="w")
        ttk.Label(frame, text="Conexão no Android").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(frame, textvariable=self.cloud_code, state="readonly").grid(
            row=2, column=1, columnspan=2, sticky="ew", padx=8, pady=(6, 0),
        )
        self.cloud_copy = ttk.Button(frame, text="Copiar", command=self._copy_cloud)
        self.cloud_copy.grid(row=2, column=3, sticky="w", pady=(6, 0))
        frame.columnconfigure(2, weight=1)
        self._update_cloud()

    def _update_cloud(self) -> None:
        if self.cloud is None:
            return
        running = self.cloud.running
        self.cloud_status.set(self.cloud.state)
        self.cloud_code.set(self.cloud.pairing)
        self.cloud_setup.configure(state="disabled" if running else "normal")
        self.cloud_toggle.configure(
            text="Pausar sincronização" if running else "Ativar sincronização",
            state="normal" if self.cloud.settings.get("connection") else "disabled",
        )
        self.cloud_copy.configure(state="normal" if self.cloud_code.get() else "disabled")
        self.cloud_renew.configure(state="normal" if running and not self.cloud.extra else "disabled")
        failures = self.cloud.failures
        self.cloud_failures.configure(text=f"Ver falhas ({len(failures)})", state="normal" if failures else "disabled")

    def _show_cloud_failures(self) -> None:
        failures = self.cloud.failures if self.cloud is not None else ()
        if failures:
            detail = "\n\n".join(f"{request_id}\n{reason}" for request_id, reason in failures)
            messagebox.showwarning("Pedidos pendentes na fila HTTPS", detail, parent=self)

    def _configure_cloud(self) -> None:
        code = simpledialog.askstring("Configurar fila HTTPS", "Cole o código HTTPS do PC fornecido pela hospedagem.",
                                      show="*", parent=self)
        if code:
            self._cloud_action(lambda: self.cloud.configure(code))

    def _toggle_cloud(self) -> None:
        self._cloud_action(self.cloud.stop if self.cloud.running else self.cloud.start)

    def _renew_cloud(self) -> None:
        if messagebox.askyesno("Trocar código", "Os celulares precisarão do novo código. Continuar?", parent=self):
            self._cloud_action(self.cloud.renew)

    def _cloud_action(self, action) -> None:
        try:
            action()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Fila HTTPS", explain("Pedidos do celular", exc), parent=self)
        self._update_cloud()

    def _copy_cloud(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.cloud_code.get())

    def _refresh(self) -> None:
        self._update_cloud()
        lan = "Rede local ativa" if self.receiver.connection else "Rede local inativa"
        self.connection_status.set(f"Internet · {self.cloud.state}     /     {lan}" if self.cloud else lan)
        report = self.report_status()
        accent = COLORS.success if report.ready else COLORS.warning
        if self.report_accent.cget("background") != accent:
            self.report_accent.configure(background=accent)
        if report.ready:
            self.report_title.set("Atacado · Relatório atualizado")
            imported = self._local_time(report.imported_at)
            expires = self._local_time(report.expires_at)
            self.report_detail.set(f"Importado em {imported}  ·  Válido até {expires}")
        else:
            self.report_title.set("Atacado · Atualização necessária")
            self.report_detail.set(report.reason)
        try:
            rows = self.receiver.store.list()
        except sqlite3.Error:
            self.refresh_timer = self.after(1500, self._refresh)
            return
        if rows != self.snapshot:
            self.snapshot = rows
            selected = self._selection()
            self.rows = {row["id"]: row for row in rows}
            pending = sum(row["status"] == "pending" for row in rows)
            self.queue_count.set(f"{len(rows)} na fila  ·  {pending} aguardando aprovação")
            self.tree.delete(*self.tree.get_children())
            for row in rows:
                data = json.loads(row["form"])
                time = self._local_time(datetime.fromisoformat(row["created_at"]))
                copies = sum(item["copies"] for item in data.get("items", [])) or 1
                self.tree.insert("", "end", iid=row["id"], values=(time, data["name"], copies, STATES[row["status"]]))
            if selected in self.rows:
                self.tree.selection_set(selected)
            self._show_selection()
        while not self.results.empty():
            request_id, warnings, error = self.results.get_nowait()
            self.working.discard(request_id)
            if error:
                messagebox.showerror("PDF do cartaz", error, parent=self)
            elif warnings:
                messagebox.showwarning("Confira o PDF antes de imprimir", "\n\n".join(warnings), parent=self)
            self._show_selection()
        self._show_selection(report)
        self.refresh_timer = self.after(1000, self._refresh)

    def _selection(self) -> str:
        items = self.tree.selection()
        return items[0] if items else ""

    def _pdf_path(self, request_id: str) -> Path:
        return self.pdf_dir / f"Cartaz-{request_id}.pdf"

    @staticmethod
    def _local_time(value: datetime) -> str:
        return value.astimezone().strftime("%d/%m %H:%M")

    def _show_selection(self, report: WholesaleReportStatus | None = None) -> None:
        request_id = self._selection()
        row = self.rows.get(request_id)
        status = row["status"] if row else ""
        ready = bool(row and self._pdf_path(request_id).is_file())
        working = request_id in self.working
        enabled = {
            "approve": status == "pending", "reject": status in ("pending", "approved") and not working,
            "pdf": status == "approved" and not ready and not working,
            "open": ready and status != "rejected", "print": status == "approved" and ready and os.name == "nt",
            "reconcile": status == "printing",
        }
        data = json.loads(row["form"]) if row else None
        blocked = bool(data and data["kind"] == "wholesale" and not (report or self.report_status()).ready)
        if blocked:
            for name in ("approve", "pdf", "open", "print"):
                enabled[name] = False
        info = ""
        if data:
            info = f"{TYPES[data['kind']]}  ·  {STATES[status]}"
            if blocked and status in ("pending", "approved"):
                info += "  ·  Relatório 782 pendente"
        if self.selection_info.get() != info:
            self.selection_info.set(info)
        clearable = any(item["status"] != "printing" for item in self.rows.values())
        self.clear_button.configure(state="normal" if clearable else "disabled")
        for name, button in self.buttons.items():
            button.configure(state="normal" if enabled[name] else "disabled")
        text = "Selecione uma solicitação para conferir os dados."
        if data:
            lines = self._request_lines(request_id, data)
            if working:
                lines.append("Preparando o PDF…")
            if row["note"]:
                lines.append(row["note"])
            text = "\n".join(lines)
        if text == getattr(self, "_detail_text", None):
            return
        self._detail_text = text
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    @staticmethod
    def _request_lines(request_id: str, data: dict) -> list[str]:
        kind = data["kind"]
        protocol = f"Protocolo {request_id}"
        lines = []
        if "items" in data:
            lines.extend((data["name"], f"Solicitante: {data['requester']}", ""))
            for item in data["items"]:
                product = item["product"]
                name = product.get("display_name") or product["original_name"]
                main = product["retail_price"] if kind == "wholesale" else product["price"]
                second = product["wholesale_price"] if kind == "wholesale" else product["app_price"]
                code = f" [{product['code']}]" if product["code"] else ""
                price = f"   |   R$ {reais(main)}" if main else ""
                if second:
                    label = "Atacado" if kind == "wholesale" else "Clube"
                    price += f"   |   {label} R$ {reais(second)}"
                minimum = f"   |   mínimo {product['quantity']} {product['unit']}" if kind == "wholesale" else ""
                lines.append(f"{item['copies']}× {name}{code}{price}{minimum}")
            return [*lines, "", protocol]
        lines.extend(f"{label}: {data[key]}" for key, label in DETAILS.items() if data.get(key))
        main = {"promotion": "Preço promocional", "club": "Preço Clube", "wholesale": "Preço de varejo"}[kind]
        second = "Preço de atacado" if kind == "wholesale" else "Preço Clube"
        lines.append(f"{main}: R$ {data['price'].replace('.', ',')}")
        if data.get("secondary_price"):
            lines[-1] += f"   |   {second}: R$ {data['secondary_price'].replace('.', ',')}"
        lost = [value for value in (data["price"], data.get("secondary_price") or "") if value.endswith(".00") and len(value) >= 6]
        if lost:  # o aplicativo do celular perdia a vírgula até o Mobile Beta 12
            shown = lost[0].replace(".", ",")
            lines.append(f"Confira o preço antes de aprovar: em celular desatualizado a vírgula se perdia (R$ {lost[0][:-5]},{lost[0][-5:-3]} chegava como R$ {shown}).")
        return [*lines, "", protocol]

    def _check_report(self, request_id: str) -> bool:
        row = self.rows.get(request_id)
        if not row:
            return False
        if json.loads(row["form"])["kind"] != "wholesale":
            return True
        report = self.report_status()
        if not report.ready:
            messagebox.showwarning("Relatório de Atacado", report.reason, parent=self)
        return report.ready

    def _approve(self) -> None:
        request_id = self._selection()
        if not self._check_report(request_id):
            return
        self.receiver.store.approve(request_id)
        self._note("poster_approved", request_id)
        self._tell_phone()
        self._refresh_now()

    def _reject(self) -> None:
        request_id = self._selection()
        if not request_id:
            return
        reason = simpledialog.askstring("Recusar solicitação", "Por que recusar? Quem pediu lê isto no celular.\n(Pode deixar em branco.)", parent=self)
        if reason is None:
            return
        self.receiver.store.reject(request_id, reason)
        self._note("poster_rejected", request_id)
        self._tell_phone()
        self._refresh_now()

    def _tell_phone(self) -> None:
        """A situação nova chega ao celular agora, sem esperar a próxima sincronização."""
        if self.cloud is not None:
            self.cloud.refresh()

    def _note(self, action: str, request_id: str) -> None:
        # O nome do produto vem do pedido guardado, não da lista na tela.
        try:
            form = json.loads(self.rows[request_id]["form"] or "{}")
        except (KeyError, IndexError, TypeError, ValueError):
            form = {}
        items = form.get("items") or []
        detail = str(form.get("name") or "") or (f"{len(items)} cartaz{'es' if len(items) != 1 else ''} do catálogo" if items else request_id)
        note(action, detail)

    def _refresh_now(self) -> None:
        if self.refresh_timer:
            self.after_cancel(self.refresh_timer)
        self._refresh()

    def _prepare(self) -> None:
        request_id = self._selection()
        row = self.rows.get(request_id)
        if not row or row["status"] != "approved" or request_id in self.working:
            return
        if not self._check_report(request_id):
            return
        request = PosterRequest(request_id, json.loads(row["form"]))
        target = self._pdf_path(request_id)
        self.working.add(request_id)
        self._show_selection()

        def generate() -> None:
            try:
                warnings = prepare_pdf(request, target)
            except Exception as exc:
                self.results.put((request_id, [], explain("Pedidos do celular", exc)))
            else:
                self.results.put((request_id, warnings, ""))

        threading.Thread(target=generate, name="sr-android-poster-pdf", daemon=True).start()

    def _open_pdf(self) -> None:
        request_id = self._selection()
        if not self._check_report(request_id):
            return
        path = self._pdf_path(request_id)
        if not path.is_file():
            return
        if os.name != "nt":
            messagebox.showinfo("PDF do cartaz", str(path), parent=self)
            return
        try:
            os.startfile(str(path))
        except OSError as exc:
            messagebox.showerror("PDF do cartaz", explain("Pedidos do celular", exc), parent=self)

    def _print(self) -> None:
        request_id = self._selection()
        path = self._pdf_path(request_id)
        if os.name != "nt" or not path.is_file():
            return
        if not self._check_report(request_id):
            return
        if not messagebox.askyesno("Imprimir cartaz", "Enviar o PDF selecionado à impressão do Windows?", parent=self):
            return
        if not self._check_report(request_id):
            return
        store = self.receiver.store
        if not store.reserve_print(request_id):
            self._refresh_now()
            return
        try:
            os.startfile(str(path), "print")
        except OSError as exc:
            store.finish_print(request_id, sent=False, note=f"Falha ao abrir a impressão: {exc}")
            messagebox.showerror("Impressão", explain("Pedidos do celular", exc), parent=self)
        else:
            store.finish_print(request_id, sent=True)
            self._note("poster_printed", request_id)
            self._tell_phone()
        self._refresh_now()

    def _reconcile(self) -> None:
        request_id = self._selection()
        answer = messagebox.askyesnocancel(
            "Conferir envio",
            "Verifique a fila da impressora. O cartaz chegou à fila?\n\n"
            "Sim: registrar o envio. Não: liberar uma nova tentativa.",
            parent=self,
        )
        if answer is not None:
            self.receiver.store.finish_print(request_id, sent=answer)
            self._tell_phone()
            self._refresh_now()
