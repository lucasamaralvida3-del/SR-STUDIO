from __future__ import annotations

import json
import os
import queue
import sqlite3
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from srstudio.mobile.cloud import CloudSync
from srstudio.mobile.printing import prepare_pdf
from srstudio.mobile.receiver import RequestReceiver, local_addresses
from srstudio.mobile.requests import PosterRequest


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
    def __init__(self, parent, receiver: RequestReceiver, pdf_dir: Path, cloud: CloudSync | None = None) -> None:
        super().__init__(parent)
        self.title("SR Studio · Solicitações Android")
        self.geometry("900x690" if cloud else "880x580")
        self.minsize(680, 595 if cloud else 490)
        self.receiver = receiver
        self.pdf_dir = pdf_dir
        self.rows: dict[str, sqlite3.Row] = {}
        self.snapshot = None
        self.working: set[str] = set()
        self.results: queue.Queue = queue.Queue()
        self.cloud = cloud

        if cloud is not None:
            self._build_cloud()

        connection = ttk.LabelFrame(self, text="Recebimento pela rede local", padding=12)
        connection.pack(fill="x", padx=14, pady=12)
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

        table = ttk.Frame(self)
        table.pack(fill="both", expand=True, padx=14)
        columns = ("date", "product", "copies", "requester", "state")
        self.tree = ttk.Treeview(table, columns=columns, show="headings", selectmode="browse", height=8)
        for col, title, width in zip(
            columns, ("Recebido", "Produto / campanha", "Cartazes", "Solicitante", "Situação"), (135, 265, 62, 120, 135),
        ):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, minwidth=55 if col == "copies" else 105)
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._show_selection())

        details = ttk.Frame(self)
        details.pack(fill="x", padx=14, pady=8)
        self.detail = tk.Text(details, height=7, wrap="word", state="disabled", padx=8, pady=5)
        detail_scroll = ttk.Scrollbar(details, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=detail_scroll.set)
        self.detail.pack(side="left", fill="x", expand=True)
        detail_scroll.pack(side="right", fill="y")
        actions = ttk.Frame(self)
        actions.pack(fill="x", padx=14, pady=(0, 12))
        self.buttons = {}
        for name, label, command in (
            ("approve", "Aprovar", self._approve),
            ("reject", "Recusar", self._reject),
            ("pdf", "Preparar PDF", self._prepare),
            ("open", "Abrir PDF", self._open_pdf),
            ("print", "Imprimir", self._print),
            ("reconcile", "Conferir envio", self._reconcile),
        ):
            button = ttk.Button(actions, text=label, command=command)
            button.pack(side="left", padx=(0, 5))
            self.buttons[name] = button
        self._refresh()
        self._show_selection()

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
                messagebox.showerror("Conexão Android", f"Não foi possível ativar o recebimento.\n\n{exc}", parent=self)
        self._update_connection()

    def _copy_connection(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.pairing.get())

    def _build_cloud(self) -> None:
        frame = ttk.LabelFrame(self, text="Recebimento pela internet (HTTPS)", padding=12)
        frame.pack(fill="x", padx=14, pady=(12, 0))
        self.cloud_status = tk.StringVar()
        self.cloud_code = tk.StringVar()
        ttk.Label(frame, textvariable=self.cloud_status).grid(row=0, column=0, columnspan=3, sticky="w")
        self.cloud_setup = ttk.Button(frame, text="Configurar PC", command=self._configure_cloud)
        self.cloud_setup.grid(row=1, column=0, sticky="w")
        self.cloud_toggle = ttk.Button(frame, command=self._toggle_cloud)
        self.cloud_toggle.grid(row=1, column=1, sticky="w", padx=8)
        self.cloud_renew = ttk.Button(frame, text="Trocar código Android", command=self._renew_cloud)
        self.cloud_renew.grid(row=1, column=2, sticky="w")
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
        self.cloud_renew.configure(state="normal" if running else "disabled")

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
            messagebox.showerror("Fila HTTPS", str(exc), parent=self)
        self._update_cloud()

    def _copy_cloud(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.cloud_code.get())

    def _refresh(self) -> None:
        self._update_cloud()
        try:
            rows = self.receiver.store.list()
        except sqlite3.Error:
            self.refresh_timer = self.after(1500, self._refresh)
            return
        if rows != self.snapshot:
            self.snapshot = rows
            selected = self._selection()
            self.rows = {row["id"]: row for row in rows}
            self.tree.delete(*self.tree.get_children())
            for row in rows:
                data = json.loads(row["form"])
                time = row["created_at"][:16].replace("T", " ")
                copies = sum(item["copies"] for item in data.get("items", [])) or 1
                self.tree.insert("", "end", iid=row["id"], values=(time, data["name"], copies, data["requester"], STATES[row["status"]]))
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
        self.refresh_timer = self.after(1000, self._refresh)

    def _selection(self) -> str:
        items = self.tree.selection()
        return items[0] if items else ""

    def _pdf_path(self, request_id: str) -> Path:
        return self.pdf_dir / f"Cartaz-{request_id}.pdf"

    def _show_selection(self) -> None:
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
        for name, button in self.buttons.items():
            button.configure(state="normal" if enabled[name] else "disabled")
        text = "Selecione uma solicitação para conferir os dados."
        if row:
            data = json.loads(row["form"])
            lines = self._request_lines(request_id, data)
            if working:
                lines.append("Preparando o PDF…")
            if row["note"]:
                lines.append(row["note"])
            text = "\n".join(lines)
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    @staticmethod
    def _request_lines(request_id: str, data: dict) -> list[str]:
        kind = data["kind"]
        lines = [f"{TYPES[kind]}   |   Protocolo {request_id}"]
        if "items" in data:
            lines.append(f"{data['name']}   |   Solicitante: {data['requester']}")
            for item in data["items"]:
                product = item["product"]
                name = product.get("display_name") or product["original_name"]
                main = product["retail_price"] if kind == "wholesale" else product["price"]
                second = product["wholesale_price"] if kind == "wholesale" else product["app_price"]
                code = f" [{product['code']}]" if product["code"] else ""
                price = f"   |   R$ {main.replace('.', ',')}" if main else ""
                if second:
                    label = "Atacado" if kind == "wholesale" else "Clube"
                    price += f"   |   {label} R$ {second.replace('.', ',')}"
                minimum = f"   |   mínimo {product['quantity']} {product['unit']}" if kind == "wholesale" else ""
                lines.append(f"{item['copies']}× {name}{code}{price}{minimum}")
            return lines
        lines.extend(f"{label}: {data[key]}" for key, label in DETAILS.items() if data.get(key))
        main = {"promotion": "Preço promocional", "club": "Preço Clube", "wholesale": "Preço de varejo"}[kind]
        second = "Preço de atacado" if kind == "wholesale" else "Preço Clube"
        lines.append(f"{main}: R$ {data['price'].replace('.', ',')}")
        if data.get("secondary_price"):
            lines[-1] += f"   |   {second}: R$ {data['secondary_price'].replace('.', ',')}"
        return lines

    def _approve(self) -> None:
        self.receiver.store.approve(self._selection())
        self._refresh_now()

    def _reject(self) -> None:
        request_id = self._selection()
        if request_id and messagebox.askyesno("Recusar solicitação", "Recusar o cartaz selecionado?", parent=self):
            self.receiver.store.reject(request_id)
            self._refresh_now()

    def _refresh_now(self) -> None:
        if self.refresh_timer:
            self.after_cancel(self.refresh_timer)
        self._refresh()

    def _prepare(self) -> None:
        request_id = self._selection()
        row = self.rows.get(request_id)
        if not row or row["status"] != "approved" or request_id in self.working:
            return
        request = PosterRequest(request_id, json.loads(row["form"]))
        target = self._pdf_path(request_id)
        self.working.add(request_id)
        self._show_selection()

        def generate() -> None:
            try:
                warnings = prepare_pdf(request, target)
            except Exception as exc:
                self.results.put((request_id, [], str(exc)))
            else:
                self.results.put((request_id, warnings, ""))

        threading.Thread(target=generate, name="sr-android-poster-pdf", daemon=True).start()

    def _open_pdf(self) -> None:
        path = self._pdf_path(self._selection())
        if os.name != "nt":
            messagebox.showinfo("PDF do cartaz", str(path), parent=self)
            return
        try:
            os.startfile(str(path))
        except OSError as exc:
            messagebox.showerror("PDF do cartaz", str(exc), parent=self)

    def _print(self) -> None:
        request_id = self._selection()
        path = self._pdf_path(request_id)
        if os.name != "nt" or not path.is_file():
            return
        if not messagebox.askyesno("Imprimir cartaz", "Enviar o PDF selecionado à impressão do Windows?", parent=self):
            return
        store = self.receiver.store
        if not store.reserve_print(request_id):
            self._refresh_now()
            return
        try:
            os.startfile(str(path), "print")
        except OSError as exc:
            store.finish_print(request_id, sent=False, note=f"Falha ao abrir a impressão: {exc}")
            messagebox.showerror("Impressão", str(exc), parent=self)
        else:
            store.finish_print(request_id, sent=True)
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
            self._refresh_now()
