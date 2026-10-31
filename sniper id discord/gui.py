# ====================== GIAO DIỆN (phong cách terminal / TUI) ======================

BG = "#121a21"          # nền
OUTER = "#2f9fd6"       # viền ngoài (xanh lam)
BORDER = "#b9c4cc"      # viền các khung
ENTRY_BG = "#1b2732"
TXT = "#e6edf3"
DIM = "#8493a0"
SALMON = "#f28b82"      # màu danh sách tên
CYAN = "#4fc3f7"
GREEN = "#7ee0c3"
YELLOW = "#e6db74"
ORANGE = "#ffa657"
PURPLE = "#c792ea"
RED = "#ff5c57"
RAINBOW = [RED, ORANGE, YELLOW, "#4ade80", CYAN, "#8b9bff", PURPLE]

FONTS = {}


def init_fonts(root) -> None:
    families = set(tkfont.families(root))
    base = next((f for f in ("JetBrains Mono", "Menlo", "SF Mono", "Cascadia Mono", "Consolas",
                             "DejaVu Sans Mono", "Courier New") if f in families), "Courier")
    FONTS["n"] = tkfont.Font(root=root, family=base, size=11)
    FONTS["b"] = tkfont.Font(root=root, family=base, size=11, weight="bold")
    FONTS["i"] = tkfont.Font(root=root, family=base, size=11, slant="italic")
    FONTS["u"] = tkfont.Font(root=root, family=base, size=11, underline=True)
    FONTS["big"] = tkfont.Font(root=root, family=base, size=13)


class Box(tk.Frame):
    """Khung có viền, tiêu đề nằm ngay trên đường viền - giống các pane trong terminal."""

    def __init__(self, parent, color: str = BORDER, pad=(14, 12)):
        super().__init__(parent, bg=BG, highlightbackground=color,
                         highlightcolor=color, highlightthickness=1)
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True, padx=12, pady=pad)

    def _row(self, items, **place):
        row = tk.Frame(self, bg=BG)
        labels = []
        for text, fg, style in items:
            lb = tk.Label(row, text=text, fg=fg, bg=BG, font=FONTS[style], padx=0, pady=0, bd=0)
            lb.pack(side="left")
            labels.append(lb)
        row.place(bordermode="outside", **place)
        return labels

    def title(self, items):
        return self._row(items, x=16, y=0, anchor="w")

    def title_right(self, items):
        return self._row(items, relx=1.0, x=-16, y=0, anchor="e")

    def footer(self, items):
        return self._row(items, x=16, rely=1.0, y=0, anchor="w")

    def footer_right(self, items):
        return self._row(items, relx=1.0, x=-16, rely=1.0, y=0, anchor="e")

    def hint_bar(self, hints):
        """hints: [(phím, mô tả, màu phím, hàm)] - bấm chuột vào cũng chạy được."""
        row = tk.Frame(self, bg=BG)
        for key, text, color, cmd in hints:
            k = tk.Label(row, text=key, fg=color, bg=BG, font=FONTS["u"], padx=0, pady=0, bd=0, cursor="hand2")
            d = tk.Label(row, text=f":{text}  ", fg=color, bg=BG, font=FONTS["n"], padx=0, pady=0, bd=0, cursor="hand2")
            k.pack(side="left")
            d.pack(side="left")
            for w in (k, d):
                w.bind("<Button-1>", lambda e, c=cmd: c())
        row.place(bordermode="outside", x=16, rely=1.0, y=0, anchor="w")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1120x740")
        self.minsize(960, 640)
        self.configure(bg=BG)
        init_fonts(self)

        self.q = queue.Queue()
        self.worker = None
        self.started_at = None
        self.names_file = None
        self.pane = "found"
        self.log_n = 0
        self.help_win = None
        self.cd_end, self.cd_total, self.cd_why = None, 1.0, ""

        self._build()
        self._load_names_into_editor()
        self.add_log("sẵn sàng. dán token rồi bấm s (hoặc ▶ start) để bắt đầu.", "info")
        self._update_countdown()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind("<Key>", self.on_key)
        self.bind_all("<Button-1>", self._click_focus, add="+")
        self.focus_set()
        self.after(100, self._poll)
        self.after(1000, self._tick)
        self.after(200, self._tick_countdown)

    # ------------------------------ dựng giao diện ------------------------------
    def _build(self) -> None:
        outer = Box(self, color=OUTER)
        outer.pack(fill="both", expand=True, padx=14, pady=14)

        head = outer.title([(APP_NAME, CYAN, "b"), (" | ", DIM, "n"), ("● idle", DIM, "n")])
        self.state_lb = head[2]
        ctl = outer.title_right([("▶ start", GREEN, "u"), ("   ", DIM, "n"), ("■ stop", RED, "u")])
        for lb, cmd in ((ctl[0], self.start), (ctl[2], self.stop)):
            lb.config(cursor="hand2")
            lb.bind("<Button-1>", lambda e, c=cmd: c())

        outer.hint_bar([
            ("q", "quit", RED, self.on_close),
            ("?", "help", CYAN, self.show_help),
            ("s", "start", CYAN, self.start),
            ("x", "stop", CYAN, self.stop),
            ("w", "watch", CYAN, self.toggle_pane),
            ("y", "copy", CYAN, self.copy_selected),
            ("c", "clear", CYAN, self.clear_log),
            ("t", "token", CYAN, self.toggle_token),
            ("m", "style", CYAN, self.toggle_style),
        ])

        cols = outer.body
        cols.columnconfigure(0, weight=2, uniform="c", minsize=300)
        cols.columnconfigure(1, weight=5, uniform="c")
        cols.rowconfigure(0, weight=1)
        left = tk.Frame(cols, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        right = tk.Frame(cols, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")

        self._build_left(left)
        self._build_right(right)

    def _entry(self, parent, **kw) -> tk.Entry:
        return tk.Entry(parent, bg=ENTRY_BG, fg=TXT, insertbackground=GREEN, relief="flat", bd=0,
                        highlightthickness=0, font=FONTS["n"], disabledbackground=ENTRY_BG,
                        disabledforeground=DIM, **kw)

    def _build_left(self, left: tk.Frame) -> None:
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)

        # --- khung danh sách: found | watch ---
        self.list_box = Box(left)
        self.list_box.grid(row=0, column=0, sticky="nsew")
        tabs = self.list_box.title([("found", TXT, "b"), (" | ", DIM, "n"), ("watch", DIM, "n")])
        self.tab_found, self.tab_watch = tabs[0], tabs[2]
        for lb, name in ((self.tab_found, "found"), (self.tab_watch, "watch")):
            lb.config(cursor="hand2")
            lb.bind("<Button-1>", lambda e, n=name: self.show_pane(n))
        self.list_info = self.list_box.footer([("", DIM, "n")])[0]
        cnt = self.list_box.footer_right([("w", CYAN, "u"), (":switch pane (", DIM, "n"),
                                          ("0", SALMON, "n"), (")", DIM, "n")])
        self.count_lb = cnt[2]

        body = self.list_box.body
        self.found_list = tk.Listbox(body, bg=BG, fg=SALMON, font=FONTS["big"], relief="flat", bd=0,
                                     highlightthickness=0, selectbackground=SALMON, selectforeground=BG,
                                     activestyle="none", exportselection=False)
        self.found_list.pack(fill="both", expand=True)
        self.found_list.bind("<Double-Button-1>", lambda e: self.copy_selected())
        self.found_hint = tk.Label(body, text="chưa có tên trống...", fg=DIM, bg=BG, font=FONTS["i"])
        self.found_hint.place(x=2, y=2)

        self.watch_text = tk.Text(body, bg=BG, fg=SALMON, insertbackground=GREEN, relief="flat", bd=0,
                                  highlightthickness=0, font=FONTS["big"], wrap="none", undo=True,
                                  padx=0, pady=0)
        self.watch_text.bind("<KeyRelease>", lambda e: self._update_names_info())
        self.watch_text.bind("<Control-s>", lambda e: (self.save_names(), "break")[1])

        # --- token ---
        tbox = Box(left, pad=(10, 10))
        tbox.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        tbox.title_right([("[token]", GREEN, "n")])
        tf = tbox.footer([("t", CYAN, "u"), (":show/hide", DIM, "n")])
        for lb in tf:
            lb.config(cursor="hand2")
            lb.bind("<Button-1>", lambda e: self.toggle_token())
        self.token_var = tk.StringVar(value=os.getenv("DISCORD_TOKEN", ""))
        self.token_entry = self._entry(tbox.body, textvariable=self.token_var, show="•")
        self.token_entry.pack(fill="x", ipady=4)

        # --- config ---
        cbox = Box(left, pad=(10, 10))
        cbox.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        cbox.title_right([("[config]", GREEN, "n")])
        cf = cbox.footer([("m", CYAN, "u"), (":toggle style", DIM, "n")])
        for lb in cf:
            lb.config(cursor="hand2")
            lb.bind("<Button-1>", lambda e: self.toggle_style())
        cb = cbox.body
        cb.columnconfigure(1, weight=1)
        self.rand_var = tk.StringVar(value="200")
        self.rest_var = tk.StringVar(value="45")
        tk.Label(cb, text="rand/vòng", fg=DIM, bg=BG, font=FONTS["n"]).grid(row=0, column=0, sticky="w", pady=2)
        self.rand_entry = self._entry(cb, textvariable=self.rand_var, width=8)
        self.rand_entry.grid(row=0, column=1, sticky="e", pady=2, ipady=2)
        tk.Label(cb, text="nghỉ (giây)", fg=DIM, bg=BG, font=FONTS["n"]).grid(row=1, column=0, sticky="w", pady=2)
        self.rest_entry = self._entry(cb, textvariable=self.rest_var, width=8)
        self.rest_entry.grid(row=1, column=1, sticky="e", pady=2, ipady=2)
        tk.Label(cb, text="kiểu quét", fg=DIM, bg=BG, font=FONTS["n"]).grid(row=2, column=0, sticky="w", pady=2)
        self.style_lb = tk.Label(cb, text="mixed", fg=YELLOW, bg=BG, font=FONTS["b"], cursor="hand2")
        self.style_lb.grid(row=2, column=1, sticky="e", pady=2)
        self.style_lb.bind("<Button-1>", lambda e: self.toggle_style())
        self.style_value = "mixed"

    def _build_right(self, right: tk.Frame) -> None:
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=3)
        right.rowconfigure(2, weight=2)

        # --- log (có số dòng như khung preview) ---
        lbox = Box(right)
        lbox.grid(row=0, column=0, sticky="nsew")
        lbox.title([("log", TXT, "i")])
        lbox.footer([("c", CYAN, "u"), (":clear", DIM, "n")])
        self.log_text = tk.Text(lbox.body, bg=BG, fg=TXT, relief="flat", bd=0, highlightthickness=0,
                                font=FONTS["n"], wrap="word", state="disabled", padx=0, pady=0,
                                cursor="arrow")
        self.log_text.pack(fill="both", expand=True)
        for tag, color in (("ln", DIM), ("ts", DIM), ("info", TXT), ("good", GREEN),
                           ("warn", YELLOW), ("error", RED)):
            self.log_text.tag_config(tag, foreground=color)

        # --- đếm ngược ---
        cbox = Box(right, pad=(12, 10))
        cbox.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        cbox.title([("wait()", TXT, "i")])
        self.cd_label = tk.Label(cbox.body, text="<idle>", fg=DIM, bg=BG, font=FONTS["big"], anchor="w")
        self.cd_label.pack(fill="x")

        # --- thống kê ---
        sbox = Box(right)
        sbox.grid(row=2, column=0, sticky="nsew", pady=(8, 0))
        sbox.title([("stats", TXT, "i")])
        self.data_lb = sbox.footer([("", DIM, "n")])[0]
        rows = [
            ("phase", "phase", TXT), ("checked", "đã quét", CYAN), ("found", "tên trống", GREEN),
            ("limited", "bị rate limit", ORANGE), ("delay", "độ trễ", PURPLE),
            ("uptime", "chạy được", YELLOW), ("current", "đang check", SALMON),
        ]
        sb = sbox.body
        sb.columnconfigure(1, weight=1)
        self.stat_lb = {}
        for i, (key, caption, color) in enumerate(rows):
            tk.Label(sb, text=caption, fg=DIM, bg=BG, font=FONTS["n"], anchor="w").grid(
                row=i, column=0, sticky="w", padx=(0, 18))
            lb = tk.Label(sb, text="-", fg=color, bg=BG, font=FONTS["b"], anchor="w")
            lb.grid(row=i, column=1, sticky="w")
            self.stat_lb[key] = lb
        self.stat_lb["checked"].config(text="0")
        self.stat_lb["found"].config(text="0")
        self.stat_lb["limited"].config(text="0")
        self.stat_lb["uptime"].config(text="00:00:00")

    # ------------------------------ phím tắt ------------------------------
    def _in_text_field(self) -> bool:
        try:
            return isinstance(self.focus_get(), (tk.Entry, tk.Text))
        except Exception:
            return False

    def on_key(self, e) -> None:
        if self._in_text_field():
            if e.keysym == "Escape":
                self.focus_set()
            return
        actions = {
            "q": self.on_close, "s": self.start, "x": self.stop, "w": self.toggle_pane,
            "y": self.copy_selected, "c": self.clear_log, "t": self.toggle_token,
            "m": self.toggle_style, "question": self.show_help,
        }
        fn = actions.get(e.keysym.lower())
        if fn:
            fn()

    def _click_focus(self, e) -> None:
        if not isinstance(e.widget, (tk.Entry, tk.Text)):
            self.focus_set()

    def show_help(self) -> None:
        if self.help_win is not None and self.help_win.winfo_exists():
            self.help_win.destroy()
            return
        win = tk.Toplevel(self)
        self.help_win = win
        win.configure(bg=BG)
        win.title("help")
        win.transient(self)
        box = Box(win, color=CYAN)
        box.pack(fill="both", expand=True, padx=12, pady=12)
        box.title([("help", TXT, "i")])
        box.footer([("esc", RED, "u"), (":close", DIM, "n")])
        rows = [
            ("s", "bắt đầu quét"), ("x", "dừng"), ("w", "chuyển found / watch"),
            ("y", "sao chép tên đang chọn (hoặc nhấp đúp)"), ("c", "xóa log"),
            ("t", "hiện / ẩn token"), ("m", "đổi kiểu quét mixed / any"),
            ("ctrl+s", "lưu danh sách watch"), ("esc", "thoát ô nhập, quay lại phím tắt"),
            ("q", "thoát"),
        ]
        for i, (k, d) in enumerate(rows):
            tk.Label(box.body, text=k, fg=CYAN, bg=BG, font=FONTS["b"], anchor="w").grid(
                row=i, column=0, sticky="w", padx=(0, 20), pady=1)
            tk.Label(box.body, text=d, fg=TXT, bg=BG, font=FONTS["n"], anchor="w").grid(
                row=i, column=1, sticky="w", pady=1)
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Key-question>", lambda e: win.destroy())
        win.geometry(f"+{self.winfo_x() + 120}+{self.winfo_y() + 120}")

    # ------------------------------ danh sách / watch ------------------------------
    def show_pane(self, name: str) -> None:
        if name == self.pane:
            return
        if self.pane == "watch":
            self.save_names()
        self.pane = name
        if name == "found":
            self.watch_text.pack_forget()
            self.found_list.pack(fill="both", expand=True)
            if self.found_list.size() == 0:
                self.found_hint.place(x=2, y=2)
            self.tab_found.config(font=FONTS["b"], fg=TXT)
            self.tab_watch.config(font=FONTS["n"], fg=DIM)
        else:
            self.found_list.pack_forget()
            self.found_hint.place_forget()
            self.watch_text.pack(fill="both", expand=True)
            self.watch_text.focus_set()
            self.tab_watch.config(font=FONTS["b"], fg=TXT)
            self.tab_found.config(font=FONTS["n"], fg=DIM)
        self._update_count()

    def toggle_pane(self) -> None:
        self.show_pane("watch" if self.pane == "found" else "found")

    def _valid_names(self) -> tuple:
        lines = self.watch_text.get("1.0", "end").splitlines()
        names = {l.strip().lower() for l in lines if l.strip() and not l.strip().startswith("#")}
        valid = sum(1 for n in names if is_valid(n))
        return valid, len(names) - valid

    def _update_count(self) -> None:
        if self.pane == "found":
            self.count_lb.config(text=str(self.found_list.size()))
        else:
            self.count_lb.config(text=str(self._valid_names()[0]))

    def _update_names_info(self) -> None:
        valid, bad = self._valid_names()
        self.list_info.config(text=f"{bad} dòng sai" if bad else "", fg=ORANGE)
        self._update_count()

    def _names_path(self) -> str:
        if not self.names_file:
            self.names_file = os.path.join(writable_dir(), "names.txt")
        return self.names_file

    def _load_names_into_editor(self) -> None:
        try:
            path = self._names_path()
            ensure_names_file(path)
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.data_lb.config(text=os.path.dirname(path))
        except (Stop, OSError) as e:
            self.add_log(f"không đọc được names.txt: {e}", "error")
            return
        self.watch_text.delete("1.0", "end")
        self.watch_text.insert("1.0", content)
        self._update_names_info()

    def save_names(self) -> bool:
        try:
            with open(self._names_path(), "w", encoding="utf-8") as f:
                f.write(self.watch_text.get("1.0", "end").rstrip() + "\n")
        except (Stop, OSError) as e:
            messagebox.showerror(APP_NAME, f"Không lưu được names.txt:\n{e}")
            return False
        self._update_names_info()
        return True

    def copy_selected(self) -> None:
        if self.found_list.size() == 0:
            return
        sel = self.found_list.curselection()
        item = self.found_list.get(sel[0] if sel else 0)
        self.clipboard_clear()
        self.clipboard_append(item)
        self.add_log(f"đã sao chép: {item}", "info")

    # ------------------------------ ô nhập / cấu hình ------------------------------
    def toggle_token(self) -> None:
        self.token_entry.config(show="" if self.token_entry.cget("show") else "•")

    def toggle_style(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        self.style_value = "any" if self.style_value == "mixed" else "mixed"
        self.style_lb.config(text=self.style_value)

    # ------------------------------ điều khiển ------------------------------
    def set_state(self, text: str, color: str) -> None:
        self.state_lb.config(text=f"● {text}", fg=color)

    def _set_running(self, running: bool) -> None:
        for w in (self.token_entry, self.rand_entry, self.rest_entry):
            w.config(state="disabled" if running else "normal")
        if running:
            self.set_state("running", GREEN)

    def start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        token = self.token_var.get().strip().strip('"').strip("'")
        if not token:
            messagebox.showwarning(APP_NAME, "Hãy dán token vào ô [token] trước khi bắt đầu.")
            self.token_entry.focus_set()
            return
        try:
            rand = max(0, int(self.rand_var.get()))
            rest = max(5, int(self.rest_var.get()))
        except ValueError:
            messagebox.showwarning(APP_NAME, "rand/vòng và nghỉ (giây) phải là số.")
            return
        if self.pane == "watch" or True:
            if not self.save_names():
                return

        cfg = {"random_per_cycle": rand, "rest": rest, "style": self.style_value}
        for key in ("checked", "found", "limited"):
            self.stat_lb[key].config(text="0")
        self.stat_lb["delay"].config(text="-")
        self.stat_lb["current"].config(text="-")
        self.started_at = time.time()
        self.focus_set()
        self._set_running(True)
        self.add_log("bắt đầu...", "info")
        self.worker = Worker(token, cfg, self.q)
        self.worker.start()

    def stop(self) -> None:
        if self.worker and self.worker.is_alive():
            self.worker.stop_event.set()
            self.set_state("stopping", YELLOW)

    def on_close(self) -> None:
        if self.worker and self.worker.is_alive():
            self.worker.stop_event.set()
        self.destroy()

    # ------------------------------ log ------------------------------
    def add_log(self, text: str, level: str = "info") -> None:
        self.log_n += 1
        t = self.log_text
        t.config(state="normal")
        t.insert("end", f"{self.log_n:>4} ", "ln")
        t.insert("end", time.strftime("%H:%M:%S") + "  ", "ts")
        t.insert("end", text + "\n", level)
        if int(t.index("end-1c").split(".")[0]) > 600:
            t.delete("1.0", "101.0")
        t.see("end")
        t.config(state="disabled")

    def clear_log(self) -> None:
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")
        self.log_n = 0

    # ------------------------------ đếm ngược ------------------------------
    @staticmethod
    def _fmt_secs(sec: float) -> str:
        sec = int(round(sec))
        return f"{sec // 60}:{sec % 60:02d}" if sec >= 60 else f"{sec}s"

    def _set_countdown(self, data) -> None:
        if data is None:
            self.cd_end = None
        else:
            self.cd_end, self.cd_total, self.cd_why = data
        self._update_countdown()

    def _update_countdown(self) -> None:
        if self.cd_end is None:
            self.cd_label.config(text="<idle>", fg=DIM)
            return
        remaining = max(0.0, self.cd_end - time.time())
        progress = 1 - remaining / max(self.cd_total, 0.1)
        width = 26
        filled = max(0, min(width, int(width * progress)))
        bar = "█" * filled + "░" * (width - filled)
        color = RAINBOW[int(time.time() * 2) % len(RAINBOW)]
        self.cd_label.config(text=f"⏳ {self.cd_why}  {bar}  còn {self._fmt_secs(remaining)}", fg=color)

    def _tick_countdown(self) -> None:
        self._update_countdown()
        self.after(200, self._tick_countdown)

    # ------------------------------ nhận tin từ luồng nền ------------------------------
    def _beep(self) -> None:
        try:
            import winsound
            winsound.Beep(1000, 400)
        except Exception:
            self.bell()

    def _poll(self) -> None:
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "log":
                    self.add_log(*data)
                elif kind == "status":
                    self.stat_lb["phase"].config(text=data)
                elif kind == "stats":
                    self.stat_lb["checked"].config(text=str(data["checked"]))
                    self.stat_lb["found"].config(text=str(data["found"]))
                    self.stat_lb["limited"].config(text=str(data["limited"]))
                    self.stat_lb["delay"].config(text=f"{data['delay']:.1f}s")
                    if data.get("current"):
                        self.stat_lb["current"].config(text=data["current"])
                elif kind == "found":
                    self.found_hint.place_forget()
                    self.found_list.insert(0, data)
                    self.found_list.selection_clear(0, "end")
                    self.found_list.selection_set(0)
                    self._update_count()
                    self._beep()
                elif kind == "countdown":
                    self._set_countdown(data)
                elif kind == "done":
                    self._set_countdown(None)
                    self._set_running(False)
                    self.started_at = None
                    if data == "Đã dừng.":
                        self.set_state("idle", DIM)
                    else:
                        self.set_state("stopped", RED)
                        messagebox.showinfo(APP_NAME, data)
                    self.stat_lb["phase"].config(text="-")
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _tick(self) -> None:
        if self.started_at:
            sec = int(time.time() - self.started_at)
            self.stat_lb["uptime"].config(text=f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}")
        self.after(1000, self._tick)


def main() -> None:
    try:  # chữ sắc nét trên Windows màn hình độ phân giải cao
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    App().mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        try:
            input("\nNhấn Enter để đóng cửa sổ...")
        except (EOFError, KeyboardInterrupt):
            pass