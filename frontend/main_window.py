"""Tkinter hiển thị sự kiện do các luồng mạng đưa vào hàng đợi."""

import logging
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, simpledialog, ttk

from backend.app_errors import LanError
from backend.file_transfers import percent
from .labels import CONNECTION, ERRORS, PRESENCE, TRANSFER

BACKGROUND = "#111111"
CHAT = "#0d0d0d"
SURFACE = "#1d1d1d"
TEXT = "#eeeeee"
MUTED = "#b3b3b3"
LINE = "#303030"
ACTIVE = "#333333"
FONT = ("Segoe UI", 10)
PAGE = 100


class NetworkEvents:
    def __init__(self):
        self.queue = Queue()

    def emit(self, kind, **payload):
        self.queue.put((kind, payload))


class MainWindow:
    def __init__(self, root, service, events):
        self.root = root
        self.service = service
        self.events = events
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lanlink-ui")
        self.profile = service.profile()
        self.peers = {}
        self.conversations = {}
        self.connections = {}
        self.transfers = {}
        self.messages = {}
        self.drafts = {}
        self.pending = set()
        self.read_through = {}
        self.selected = ""
        self.refresh_job = None
        self.history_request = None
        self.closing = False
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(25, self.poll_events)
        self.submit(service.start_network)
        self.refresh_conversations()
        self.submit(service.store.transfers, done=self.load_transfers)

    def build(self):
        root = self.root
        root.title("LANLink Desktop • Tkinter")
        root.geometry("900x640")
        root.minsize(620, 460)
        root.configure(bg=BACKGROUND)
        root.option_add("*Font", FONT)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background=BACKGROUND, foreground=TEXT, font=FONT)
        style.configure("TButton", background=SURFACE, foreground=TEXT, bordercolor=LINE,
                        lightcolor=LINE, darkcolor=LINE, focuscolor="#777777", padding=(10, 6))
        style.map("TButton", background=[("active", ACTIVE)], foreground=[("disabled", "#777777")])
        style.layout("Chat.Vertical.TScrollbar", [
            ("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
                ("Vertical.Scrollbar.thumb", {"sticky": "nswe"}),
            ]}),
        ])
        style.configure("Chat.Vertical.TScrollbar", background=ACTIVE, troughcolor=CHAT, bordercolor=LINE,
                        lightcolor=ACTIVE, darkcolor=ACTIVE, arrowcolor=MUTED, gripcount=0)
        style.map("Chat.Vertical.TScrollbar", background=[("disabled", CHAT), ("active", "#505050")])
        style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT,
                        borderwidth=0, relief="flat", lightcolor=LINE, darkcolor=LINE, bordercolor=LINE,
                        rowheight=28)
        style.configure("Treeview.Heading", background=BACKGROUND, foreground=MUTED, relief="flat")
        style.map("Treeview", background=[("selected", ACTIVE)], foreground=[("selected", TEXT)])

        top = ttk.Frame(root, padding=(18, 12))
        top.pack(fill="x")
        ttk.Label(top, text="LANLink", font=("Segoe UI", 14, "bold")).pack(side="left")
        self.local_status = ttk.Label(top, foreground=MUTED)
        self.local_status.pack(side="left", padx=12)
        ttk.Button(top, text="Đổi tên", command=self.rename).pack(side="right")
        self.network_label = ttk.Label(top, text="Đang khởi động…", foreground=MUTED)
        self.network_label.pack(side="right", padx=12)
        self.show_profile()
        self.rule(root)

        self.notice = ttk.Label(root, text="Enter gửi tin · Shift+Enter xuống dòng", foreground=MUTED,
                                padding=(16, 6))
        self.notice.pack(side="bottom", fill="x")
        body = ttk.Frame(root)
        body.pack(fill="both", expand=True)
        side = ttk.Frame(body, padding=(14, 14))
        side.pack(side="left", fill="y")
        ttk.Label(side, text="Thiết bị trong LAN", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.devices = ttk.Treeview(side, columns=("peer", "status"), show="headings", height=8,
                                   selectmode="browse")
        self.devices.heading("peer", text="Thiết bị")
        self.devices.heading("status", text="Trạng thái")
        self.devices.column("peer", width=104, stretch=False)
        self.devices.column("status", width=114, stretch=False)
        self.devices.bind("<<TreeviewSelect>>", self.choose_device)
        self.device_hint = ttk.Label(side, text="Chưa thấy thiết bị nào.", foreground=MUTED)
        self.device_hint.pack(side="bottom", anchor="w", pady=(6, 0))
        self.devices.pack(fill="both", expand=True, pady=(8, 0))

        self.file_panel = ttk.Frame(side)
        ttk.Label(self.file_panel, text="Tệp đã gửi và nhận", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.files = ttk.Treeview(self.file_panel, columns=("file", "progress"), show="headings",
                                 height=3, selectmode="browse")
        self.files.heading("file", text="Tệp")
        self.files.heading("progress", text="Tiến độ")
        self.files.column("file", width=142, stretch=False)
        self.files.column("progress", width=76, stretch=False, anchor="e")
        self.files.pack(fill="x", pady=(6, 3))
        self.files.bind("<Double-1>", self.open_file)
        ttk.Button(self.file_panel, text="Mở tệp đã nhận", command=self.open_file).pack(fill="x")
        tk.Frame(body, bg=LINE, width=1).pack(side="left", fill="y")

        chat = ttk.Frame(body)
        chat.pack(side="left", fill="both", expand=True)
        header = ttk.Frame(chat, padding=(16, 10))
        header.pack(fill="x")
        self.files_button = ttk.Button(header, text="Tệp", command=self.toggle_files)
        self.files_button.pack(side="right")
        self.connection_button = ttk.Button(header, text="Kết nối", command=self.toggle_connection)
        self.connection_button.pack(side="right", padx=7)
        self.title = ttk.Label(header, text="Tin nhắn", font=("Segoe UI", 11, "bold"))
        self.title.pack(anchor="w")
        self.connection = ttk.Label(header, text="Chọn thiết bị ở bên trái", foreground=MUTED)
        self.connection.pack(anchor="w", pady=(3, 0))
        self.rule(chat)

        self.older = ttk.Button(chat, text="Tải tin nhắn cũ", command=self.load_older)
        self.history = ttk.Frame(chat)
        self.history.pack(fill="both", expand=True)
        self.transcript = tk.Text(self.history, bg=CHAT, fg=TEXT, relief="flat", wrap="word", state="disabled",
                                  width=1, height=1,
                                  padx=16, pady=12, highlightthickness=0, selectbackground=ACTIVE)
        scrollbar = ttk.Scrollbar(self.history, command=self.transcript.yview, style="Chat.Vertical.TScrollbar")

        def update_scrollbar(first, last):
            if float(first) == 0 and float(last) == 1:
                scrollbar.pack_forget()
            elif not scrollbar.winfo_manager():
                scrollbar.pack(side="right", fill="y", before=self.transcript)
            scrollbar.set(first, last)

        self.transcript.configure(yscrollcommand=update_scrollbar)
        self.transcript.pack(side="left", fill="both", expand=True)
        self.transcript.tag_configure("in", lmargin1=0, lmargin2=0, rmargin=48, spacing1=9)
        self.transcript.tag_configure("out", justify="right", lmargin1=48, lmargin2=48, spacing1=9)
        self.transcript.tag_configure("meta", foreground=MUTED, font=("Segoe UI", 9), spacing3=11)

        composer = ttk.Frame(chat, padding=(14, 11))
        composer.pack(side="bottom", fill="x", before=self.history)
        tk.Frame(chat, bg=LINE, height=1).pack(side="bottom", fill="x", before=self.history)
        self.attach_button = ttk.Button(composer, text="Gửi tệp", command=self.send_file)
        self.attach_button.pack(side="left")
        self.send_button = ttk.Button(composer, text="Gửi", command=self.send_message)
        self.send_button.pack(side="right")
        self.composer = tk.Text(composer, height=2, width=1, wrap="word", bg=SURFACE, fg=TEXT,
                                insertbackground=TEXT, relief="flat", padx=8, pady=5,
                                highlightthickness=1, highlightbackground=LINE, highlightcolor=MUTED)
        self.composer.pack(side="left", fill="x", expand=True, padx=8)
        self.composer.bind("<Return>", self.send_on_enter)
        self.composer.bind("<<Modified>>", self.on_composer_changed)
        root.bind("<Control-o>", lambda event: self.send_file())
        root.bind("<Control-k>", lambda event: self.devices.focus_set())
        self.update_controls()
        self.render_messages()

    @staticmethod
    def rule(parent):
        tk.Frame(parent, bg=LINE, height=1).pack(fill="x")

    def submit(self, action, *args, done=None, failed=None):
        if self.closing:
            return

        def work():
            try:
                result = action(*args)
            except LanError as exc:
                self.events.emit("ui_error", error=exc.code, callback=failed)
            except Exception:
                logging.exception("LANLink action failed")
                self.events.emit("ui_error", error="unexpected", callback=failed)
            else:
                if done is not None:
                    self.events.emit("ui_result", callback=done, result=result)

        self.worker.submit(work)

    def poll_events(self):
        # Chỉ luồng Tk đọc sự kiện và sửa widget.
        for _ in range(100):
            try:
                kind, data = self.events.queue.get_nowait()
            except Empty:
                break
            if kind == "shutdown_complete":
                self.root.destroy()
                return
            if not self.closing:
                self.handle_event(kind, data)
        self.root.after(25, self.poll_events)

    def handle_event(self, kind, data):
        if kind == "ui_result":
            data["callback"](data["result"])
        elif kind in ("ui_error", "network_error", "action_error"):
            if data.get("callback"):
                data["callback"]()
            self.show_error(data["error"])
        elif kind == "network_changed":
            network = data["network"]
            if network["running"]:
                self.network_label.configure(text=f'{network["ip"]} · TCP {network["tcp_port"]} / UDP {network["udp_port"]}')
            else:
                self.network_label.configure(text="Mạng chưa sẵn sàng")
            if network["error"]:
                self.show_error(network["error"])
        elif kind == "profile_updated":
            self.profile = data["profile"]
            self.show_profile()
        elif kind.startswith("peer_"):
            peer = data["peer"]
            key = peer["peer_id"]
            if kind == "peer_offline":
                self.peers.pop(key, None)
                if key == self.selected:
                    self.conversations.setdefault(key, peer)
            else:
                self.peers[key] = peer
            self.render_devices()
            self.update_controls()
        elif kind == "connection_changed":
            key, state = data["peer_id"], data["state"]
            previous = self.connections.get(key)
            self.connections[key] = state
            if key == self.selected:
                if data["error"] == "peer_offline" or (previous == "connected" and state == "disconnected"):
                    self.select("")
                    self.notice.configure(text="Kết nối đã đóng. Chọn thiết bị để tiếp tục.")
                if data["error"]:
                    self.show_error(data["error"])
                self.update_controls()
        elif kind in ("message_received", "message_updated"):
            self.display_message(data["message"])
            self.schedule_refresh()
        elif kind == "transfer_updated":
            transfer = data["transfer"]
            self.transfers[transfer["transfer_id"]] = transfer
            self.render_files()
            if transfer["error"]:
                self.show_error(transfer["error"])
            elif transfer["state"] == "completed" and transfer["direction"] == "in":
                self.notice.configure(text=f'Đã nhận {transfer["filename"]}. Mở mục Tệp để xem.')

    def show_error(self, code):
        self.notice.configure(text=ERRORS.get(code, ERRORS["unexpected"]))

    def show_profile(self):
        self.local_status.configure(text=f'{self.profile["name"]} · {PRESENCE[self.profile["status"]]}')
        self.local_status.bind("<Button-1>", self.toggle_status)
        self.local_status.configure(cursor="hand2")

    def toggle_status(self, event=None):
        status = "away" if self.profile["status"] == "online" else "online"
        self.submit(self.service.update, {"status": status})

    def rename(self):
        name = simpledialog.askstring("Đổi tên", "Tên hiển thị", initialvalue=self.profile["name"], parent=self.root)
        if name is None:
            return
        name = name.strip()
        if not name or len(name) > 40 or not name.isprintable():
            self.notice.configure(text="Tên phải có từ 1 đến 40 ký tự hiển thị.")
            return
        self.submit(self.service.update, {"name": name})

    def render_devices(self):
        keys = sorted(self.peers, key=lambda key: self.peers[key]["name"].casefold())
        keys.extend(key for key in self.conversations if key not in self.peers)
        for key in self.devices.get_children():
            if key not in keys:
                self.devices.delete(key)
        for index, key in enumerate(keys):
            peer = self.peers[key] if key in self.peers else self.conversations[key]
            status = PRESENCE[peer["status"]] if key in self.peers else PRESENCE["offline"]
            unread = self.conversations.get(key, {}).get("unread", 0)
            if unread:
                status += f" · {unread}"
            values = (peer["name"], status)
            if self.devices.exists(key):
                self.devices.item(key, values=values)
                self.devices.move(key, "", index)
            else:
                self.devices.insert("", index, iid=key, values=values)
        self.device_hint.configure(text="" if self.peers else "Chưa thấy thiết bị nào.")

    def choose_device(self, event=None):
        rows = self.devices.selection()
        if rows:
            self.select(rows[0])

    def select(self, key):
        if key == self.selected:
            return
        if self.selected:
            self.drafts[self.selected] = self.composer.get("1.0", "end-1c")
        if not key:
            self.devices.selection_remove(*self.devices.selection())
        self.selected = key
        self.messages.clear()
        self.history_request = None
        self.older.pack_forget()
        self.replace_draft(self.drafts.get(key, ""))
        self.render_messages()
        self.render_files()
        self.update_controls()
        if key:
            self.read_history()
        if key in self.peers and self.connections.get(key) not in ("paused", "connected", "connecting"):
            self.submit(self.service.connect, key)

    def update_controls(self):
        key = self.selected
        peer = self.peers.get(key) or self.conversations.get(key)
        state = self.connections.get(key, "disconnected")
        online = key in self.peers
        connected = state == "connected"
        chat_available = connected or (online and state != "paused")
        self.title.configure(text=peer["name"] if peer else "Tin nhắn")
        status = CONNECTION[state] if online or connected else PRESENCE["offline"]
        self.connection.configure(text=status if peer else "Chọn thiết bị ở bên trái")
        self.composer.configure(state="normal" if chat_available else "disabled")
        self.attach_button.configure(state="normal" if online and state != "paused" else "disabled")
        self.connection_button.configure(text="Ngắt kết nối" if connected else "Kết nối",
                                         state="normal" if (online or connected) and state != "connecting" else "disabled")
        self.on_composer_changed()

    def replace_draft(self, text):
        state = self.composer.cget("state")
        self.composer.configure(state="normal")
        self.composer.delete("1.0", "end")
        self.composer.insert("1.0", text)
        self.composer.configure(state=state)

    def on_composer_changed(self, event=None):
        self.composer.edit_modified(False)
        can_send = (self.composer.cget("state") == "normal" and self.selected not in self.pending
                    and bool(self.composer.get("1.0", "end-1c").strip()))
        self.send_button.configure(state="normal" if can_send else "disabled")

    def send_on_enter(self, event):
        if event.state & 1:  # Shift+Enter thêm dòng trong ô soạn.
            return None
        self.send_message()
        return "break"

    def send_message(self):
        if self.send_button.instate(["disabled"]):
            return
        key = self.selected
        draft = self.composer.get("1.0", "end-1c")
        self.pending.add(key)
        self.on_composer_changed()

        def release():
            self.pending.discard(key)
            self.on_composer_changed()

        def accepted(message):
            if key == self.selected and self.composer.get("1.0", "end-1c") == draft:
                self.replace_draft("")
            elif key != self.selected and self.drafts.get(key) == draft:
                self.drafts.pop(key, None)
            if message["seq"] not in self.messages:
                self.display_message(message)
            release()

        self.submit(self.service.send_message, key, draft, done=accepted, failed=release)

    def display_message(self, message):
        if message["peer_id"] == self.selected:
            new_outgoing = message["direction"] == "out" and message["seq"] not in self.messages
            follow = new_outgoing or self.transcript.yview()[1] >= 0.98
            self.messages[message["seq"]] = message
            self.render_messages(follow=follow)
            if follow and message["direction"] == "in":
                self.mark_read()

    def render_messages(self, *, follow=True):
        position = self.transcript.yview()[0]
        self.transcript.configure(state="normal")
        self.transcript.delete("1.0", "end")
        if not self.messages:
            text = "Chưa có tin nhắn." if self.selected else "Mở LANLink trên máy còn lại, rồi chọn thiết bị ở bên trái."
            self.transcript.insert("end", text, "meta")
        for seq in sorted(self.messages):
            message = self.messages[seq]
            tag = message["direction"]
            stamp = datetime.fromisoformat(message["timestamp"]).astimezone().strftime("%H:%M")
            status = {"sending": "Đang gửi", "sent": "Đã xác nhận", "failed": "Gửi thất bại"}.get(message["state"])
            parts = [stamp]
            if status:
                parts.append(status)
            if message["error"]:
                parts.append(ERRORS.get(message["error"], ERRORS["unexpected"]))
            self.transcript.insert("end", message["text"] + "\n", tag)
            self.transcript.insert("end", " · ".join(parts) + "\n", (tag, "meta"))
        self.transcript.configure(state="disabled")
        if follow:
            self.transcript.see("end")
        else:
            self.transcript.yview_moveto(position)

    def load_older(self):
        if self.messages:
            self.read_history(min(self.messages))

    def read_history(self, before=None):
        if self.history_request is not None:
            return
        key = self.selected
        request = self.history_request = object()
        self.older.state(["disabled"])

        def failed():
            if self.history_request is request:
                self.history_request = None
                if before is not None:
                    self.older.state(["!disabled"])

        def loaded(rows):
            if self.history_request is not request:
                return
            self.history_request = None
            for row in rows[-PAGE:]:
                self.messages.setdefault(row["seq"], row)
            if len(rows) > PAGE:
                self.older.pack(anchor="center", pady=(5, 0), before=self.history)
                self.older.state(["!disabled"])
            else:
                self.older.pack_forget()
            self.render_messages(follow=before is None)
            if before is None:
                self.mark_read()

        self.submit(self.service.store.messages, key, before, PAGE + 1, done=loaded, failed=failed)

    def mark_read(self):
        if self.messages:
            newest = max(self.messages)
            if newest > self.read_through.get(self.selected, 0):
                self.read_through[self.selected] = newest
                self.submit(self.service.store.mark_read, self.selected, newest,
                            done=lambda result: self.schedule_refresh())

    def schedule_refresh(self):
        if self.refresh_job is None:
            self.refresh_job = self.root.after(80, self.refresh_conversations)

    def refresh_conversations(self):
        self.refresh_job = None

        def loaded(rows):
            self.conversations = {row["peer_id"]: row for row in rows}
            self.render_devices()

        self.submit(self.service.store.conversations, done=loaded)

    def toggle_connection(self):
        key = self.selected
        action = self.service.leave if self.connections.get(key) == "connected" else self.service.connect
        self.submit(action, key)

    def toggle_files(self, show=None):
        if show is None:
            show = not self.file_panel.winfo_manager()
        if show:
            self.file_panel.pack(side="bottom", fill="x", pady=(12, 0), before=self.devices)
            self.files_button.configure(text="Ẩn tệp")
        else:
            self.file_panel.pack_forget()
            self.files_button.configure(text="Tệp")

    def send_file(self):
        if self.attach_button.instate(["disabled"]):
            return
        filename = filedialog.askopenfilename(parent=self.root, title="Chọn tệp để gửi")
        if filename:
            self.toggle_files(True)
            self.submit(self.service.send_file, self.selected, Path(filename))

    def load_transfers(self, rows):
        for row in rows:
            self.transfers.setdefault(row["transfer_id"], row)
        self.render_files()

    def render_files(self):
        keys = [key for key, row in self.transfers.items() if not self.selected or row["peer_id"] == self.selected]
        for key in self.files.get_children():
            if key not in keys:
                self.files.delete(key)
        for key in keys:
            row = self.transfers[key]
            progress = percent(row["size"], row["transferred"], row["state"])
            direction = "Gửi" if row["direction"] == "out" else "Nhận"
            status = f"{progress}%" if row["state"] in ("transferring", "completed") else TRANSFER[row["state"]]
            values = (f'{direction} · {row["filename"]}', status)
            if self.files.exists(key):
                self.files.item(key, values=values)
            else:
                self.files.insert("", "end", iid=key, values=values)

    def open_file(self, event=None):
        rows = self.files.selection()
        if not rows:
            return
        name = self.transfers[rows[0]]["saved_name"]
        if not name:
            self.notice.configure(text="Chọn một tệp đã nhận hoàn tất.")
            return
        folder = self.service.config.downloads
        path = folder / name
        if path.parent != folder or path.is_symlink() or not path.is_file():
            self.notice.configure(text="Tệp đã nhận không còn trong thư mục tải xuống.")
            return
        try:
            os.startfile(path)
        except OSError:
            self.notice.configure(text="Không mở được tệp trên máy này.")

    def close(self):
        if self.closing:
            return
        self.closing = True
        if self.refresh_job is not None:
            self.root.after_cancel(self.refresh_job)
            self.refresh_job = None
        self.notice.configure(text="Đang đóng các kết nối…")

        def finish():
            try:
                self.worker.shutdown(cancel_futures=True)
                self.service.close()
            except Exception:
                logging.exception("LANLink shutdown failed")
            finally:
                self.events.emit("shutdown_complete")

        Thread(target=finish, name="lanlink-shutdown").start()
