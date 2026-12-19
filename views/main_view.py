# views/main_view.py — Màn hình chính (quản lý ghi chú)

from tkinter import messagebox
import customtkinter as ctk

from config import (
    ACCENT, ACCENT_HOVER,
    SIDEBAR, MAIN_BG, SURFACE, SURFACE_HOVER, SELECTED, BORDER,
    TEXT, MUTED,
    NEUTRAL_BUTTON, NEUTRAL_HOVER,
    DANGER_BUTTON, DANGER_HOVER, DANGER_TEXT,
    ERROR_COLOR,
    LABELS, FILTERS, FILTER_ICONS,
    FONT_FAMILY, FONT_TITLE, FONT_HEADING, FONT_LABEL,
    FONT_BODY, FONT_SMALL, FONT_TINY, FONT_CONTENT, FONT_NAV,
)
from controllers.auth_controller import AuthController
from controllers.note_controller import NoteController
from models.note import Note
from models.user import User


class _NoteDialog(ctk.CTkToplevel):
    """Hộp thoại thêm / sửa ghi chú."""

    def __init__(self, master, title_text: str, note: Note | None = None, on_save=None):
        super().__init__(master)
        self.on_save = on_save
        self.title(title_text)
        self.geometry("540x480")
        self.minsize(460, 420)
        self.configure(fg_color=MAIN_BG)
        self.transient(master.winfo_toplevel())
        self.grab_set()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        ctk.CTkLabel(
            self,
            text=title_text,
            anchor="w",
            text_color=TEXT,
            font=FONT_TITLE,
        ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 12))

        # Tiêu đề + nhãn trên cùng một khu vực
        form = ctk.CTkFrame(self, fg_color="transparent")
        form.grid(row=1, column=0, sticky="ew", padx=24)
        form.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            form,
            text="Tiêu đề",
            anchor="w",
            text_color=TEXT,
            font=(FONT_FAMILY, 12, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.title_entry = ctk.CTkEntry(
            form,
            height=38,
            corner_radius=6,
            border_color=BORDER,
            fg_color=SURFACE,
            text_color=TEXT,
            placeholder_text="Nhập tiêu đề ghi chú...",
        )
        self.title_entry.grid(row=1, column=0, sticky="ew", pady=(0, 12))

        ctk.CTkLabel(
            form,
            text="Nhãn",
            anchor="w",
            text_color=TEXT,
            font=(FONT_FAMILY, 12, "bold"),
        ).grid(row=2, column=0, sticky="w", pady=(0, 4))

        label_options = list(LABELS.keys())
        self.label_menu = ctk.CTkOptionMenu(
            form,
            values=label_options,
            height=36,
            corner_radius=6,
            fg_color=SURFACE,
            button_color=ACCENT,
            button_hover_color=ACCENT_HOVER,
            text_color=TEXT,
            dropdown_fg_color=SURFACE,
            dropdown_text_color=TEXT,
            dropdown_hover_color=SURFACE_HOVER,
            font=FONT_SMALL,
        )
        self.label_menu.grid(row=3, column=0, sticky="w", pady=(0, 12))

        ctk.CTkLabel(
            self,
            text="Nội dung",
            anchor="w",
            text_color=TEXT,
            font=(FONT_FAMILY, 12, "bold"),
        ).grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 4))

        self.content_box = ctk.CTkTextbox(
            self,
            corner_radius=6,
            border_width=1,
            border_color=BORDER,
            fg_color=SURFACE,
            text_color=TEXT,
            font=FONT_BODY,
            wrap="word",
        )
        self.content_box.grid(row=4, column=0, sticky="nsew", padx=24, pady=(0, 8))

        self.error_label = ctk.CTkLabel(
            self,
            text="",
            anchor="w",
            text_color=ERROR_COLOR,
            font=FONT_TINY,
        )
        self.error_label.grid(row=5, column=0, sticky="ew", padx=24, pady=(0, 8))

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=6, column=0, sticky="e", padx=24, pady=(0, 20))

        ctk.CTkButton(
            footer,
            text="Hủy",
            width=90,
            height=36,
            corner_radius=6,
            fg_color=NEUTRAL_BUTTON,
            hover_color=NEUTRAL_HOVER,
            text_color=TEXT,
            font=FONT_SMALL,
            command=self.destroy,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            footer,
            text="Lưu ghi chú",
            width=120,
            height=36,
            corner_radius=6,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color=("white", "#101820"),
            font=(FONT_FAMILY, 12, "bold"),
            command=self._submit,
        ).pack(side="left")

        if note is not None:
            self.title_entry.insert(0, note.title)
            if note.label in label_options:
                self.label_menu.set(note.label)
            self.content_box.insert("1.0", note.content)
        else:
            self.label_menu.set(label_options[0])

        self.bind("<Escape>", lambda _event: self.destroy())
        self.after(100, self.title_entry.focus_set)

    def _submit(self):
        title = self.title_entry.get().strip()
        label = self.label_menu.get()
        content = self.content_box.get("1.0", "end-1c")

        if callable(self.on_save):
            ok, err = self.on_save(title, label, content)
            if ok:
                self.destroy()
            else:
                self.error_label.configure(text=err or "Không thể lưu ghi chú.")


class MainView(ctk.CTkFrame):
    """Màn hình chính: sidebar + list panel + detail panel."""

    def __init__(self, master, user: User | None = None, on_logout=None):
        super().__init__(master, fg_color=MAIN_BG, corner_radius=0)
        self.user: User = user or AuthController.get_current_user() or User(
            id="", username="guest", fullname="Người dùng"
        )
        self.on_logout = on_logout or (lambda: None)
        self.active_filter = FILTERS[0]
        self.notes: list[Note] = []
        self.selected_note_id: str | None = None
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self._search_after_id = None
        self._load_error = ""

        self._build()
        self.refresh()

    # ── Layout gốc ──────────────────────────────────────────────────────────
    def _build(self):
        self.grid_columnconfigure(0, minsize=220)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()

    # ════════════════════════════════════════════════════════════════════════
    #  Sidebar
    # ════════════════════════════════════════════════════════════════════════
    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=SIDEBAR)
        sb.grid(row=0, column=0, sticky="nsew")
        sb.grid_propagate(False)

        # Tên app
        ctk.CTkLabel(
            sb, text="Ghi chú", font=FONT_TITLE, text_color=TEXT
        ).pack(anchor="w", padx=20, pady=(28, 2))
        ctk.CTkLabel(
            sb, text="Gọn gàng, dễ tìm", font=FONT_SMALL, text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(0, 20))

        # Thông tin user
        user_box = ctk.CTkFrame(
            sb, fg_color=SURFACE, corner_radius=8, border_width=1, border_color=BORDER
        )
        user_box.pack(fill="x", padx=12, pady=(0, 20))
        ctk.CTkLabel(
            user_box, text="👤", font=("Segoe UI", 20)
        ).pack(side="left", padx=(10, 6), pady=8)
        info = ctk.CTkFrame(user_box, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True, pady=8)
        ctk.CTkLabel(
            info, text=self.user.fullname or self.user.username, anchor="w",
            font=FONT_SMALL, text_color=TEXT,
        ).pack(anchor="w")
        ctk.CTkLabel(
            info, text=f"@{self.user.username}", anchor="w",
            font=("Segoe UI", 10), text_color=MUTED,
        ).pack(anchor="w")

        # Menu filter
        ctk.CTkLabel(
            sb, text="THƯ VIỆN", font=FONT_NAV, text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(0, 8))

        for name in FILTERS:
            active = name == self.active_filter
            b = ctk.CTkButton(
                sb,
                text=f"  {FILTER_ICONS[name]}   {name}",
                anchor="w",
                height=38,
                corner_radius=6,
                fg_color=SELECTED if active else "transparent",
                hover_color=SURFACE_HOVER,
                text_color=ACCENT if active else TEXT,
                font=("Segoe UI", 13, "bold" if active else "normal"),
                command=lambda n=name: self._select_filter(n),
            )
            b.pack(fill="x", padx=10, pady=2)
            self.nav_buttons[name] = b

        # Bottom: logout → switch → divider (pack bottom-up)
        ctk.CTkButton(
            sb,
            text="⏻  Đăng xuất",
            height=34,
            corner_radius=6,
            fg_color=DANGER_BUTTON,
            hover_color=DANGER_HOVER,
            text_color=DANGER_TEXT,
            font=FONT_SMALL,
            anchor="w",
            command=self._handle_logout,
        ).pack(side="bottom", fill="x", padx=10, pady=(0, 12))

        self.mode_switch = ctk.CTkSwitch(
            sb,
            text="Chế độ tối",
            text_color=TEXT,
            progress_color=ACCENT,
            font=FONT_SMALL,
            command=self._toggle_mode,
        )
        if ctk.get_appearance_mode().lower() == "dark":
            self.mode_switch.select()
        self.mode_switch.pack(side="bottom", anchor="w", padx=18, pady=(0, 10))

        ctk.CTkFrame(sb, height=1, fg_color=BORDER).pack(
            fill="x", padx=16, pady=(20, 12), side="bottom"
        )

    # ════════════════════════════════════════════════════════════════════════
    #  Khu vực chính (top bar + list panel + detail panel)
    # ════════════════════════════════════════════════════════════════════════
    def _build_main(self):
        main = ctk.CTkFrame(self, corner_radius=0, fg_color=MAIN_BG)
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=0, minsize=300)
        main.grid_columnconfigure(1, weight=1, minsize=320)
        main.grid_rowconfigure(1, weight=1)

        # ── Thanh tiêu đề ──
        top = ctk.CTkFrame(main, fg_color="transparent")
        top.grid(row=0, column=0, columnspan=2, sticky="ew", padx=22, pady=(20, 18))
        top.grid_columnconfigure(0, weight=1)

        self.header_title = ctk.CTkLabel(
            top, text=self.active_filter, anchor="w", text_color=TEXT, font=FONT_TITLE
        )
        self.header_title.grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            top,
            text="Sắp xếp và quản lý ghi chú của bạn",
            anchor="w",
            text_color=MUTED,
            font=FONT_SMALL,
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        actions = ctk.CTkFrame(top, fg_color="transparent")
        actions.grid(row=0, column=1, rowspan=2, sticky="e")

        self.search_entry = ctk.CTkEntry(
            actions,
            width=210,
            height=38,
            corner_radius=6,
            border_color=BORDER,
            fg_color=SURFACE,
            text_color=TEXT,
            placeholder_text="⌕  Tìm kiếm ghi chú...",
            placeholder_text_color=MUTED,
        )
        self.search_entry.pack(side="left", padx=(0, 10))
        self.search_entry.bind("<KeyRelease>", self._on_search_change)
        self.search_entry.bind("<Return>", lambda _e: self.refresh())

        ctk.CTkButton(
            actions,
            text="＋  Thêm ghi chú",
            height=38,
            width=142,
            corner_radius=6,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color=("white", "#101820"),
            font=FONT_SMALL,
            command=self._open_create_dialog,
        ).pack(side="left")

        # ── Danh sách ghi chú ──
        list_panel = ctk.CTkFrame(main, fg_color="transparent")
        list_panel.grid(row=1, column=0, sticky="nsew", padx=(20, 8), pady=(0, 18))
        list_panel.grid_columnconfigure(0, weight=1)
        list_panel.grid_rowconfigure(1, weight=1)

        list_hdr = ctk.CTkFrame(list_panel, fg_color="transparent")
        list_hdr.grid(row=0, column=0, sticky="ew", padx=4, pady=(0, 8))
        list_hdr.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            list_hdr, text="Ghi chú", text_color=TEXT, font=FONT_HEADING
        ).grid(row=0, column=0, sticky="w")
        self.count_label = ctk.CTkLabel(
            list_hdr, text="0", text_color=MUTED, font=FONT_TINY
        )
        self.count_label.grid(row=0, column=1, sticky="e")

        self.list_frame = ctk.CTkScrollableFrame(
            list_panel,
            width=280,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color=BORDER,
            scrollbar_button_hover_color=MUTED,
        )
        self.list_frame.grid(row=1, column=0, sticky="nsew")

        # ── Chi tiết ghi chú ──
        self.detail = ctk.CTkFrame(
            main,
            corner_radius=8,
            fg_color=SURFACE,
            border_width=1,
            border_color=BORDER,
        )
        self.detail.grid(row=1, column=1, sticky="nsew", padx=(8, 20), pady=(0, 18))
        self.detail.grid_columnconfigure(0, weight=1)
        self.detail.grid_rowconfigure(3, weight=1)

    # ════════════════════════════════════════════════════════════════════════
    #  Làm mới & Tương tác dữ liệu
    # ════════════════════════════════════════════════════════════════════════
    def refresh(self, select_note_id: str | None = None):
        keyword = self.search_entry.get().strip()
        self.notes, self._load_error = NoteController.get_notes_with_status(
            self.user.id, self.active_filter, keyword
        )
        self.count_label.configure(text="—" if self._load_error else str(len(self.notes)))

        if select_note_id is not None:
            self.selected_note_id = select_note_id

        # Giữ ghi chú đang chọn nếu còn trong danh sách, ngược lại chọn phần tử đầu
        selected_note = next(
            (n for n in self.notes if n.id == self.selected_note_id), None
        )
        if selected_note is None:
            selected_note = self.notes[0] if self.notes else None
            self.selected_note_id = selected_note.id if selected_note else None

        self._render_list()
        self._show_detail(selected_note)

    def _render_list(self):
        for widget in self.list_frame.winfo_children():
            widget.destroy()

        if self._load_error:
            ctk.CTkLabel(
                self.list_frame,
                text=self._load_error,
                text_color=ERROR_COLOR,
                font=FONT_SMALL,
                wraplength=250,
                justify="center",
            ).pack(pady=36, padx=12)
            return

        if not self.notes:
            empty_msg = (
                "Thùng rác trống."
                if self.active_filter == "Thùng rác"
                else "Không có ghi chú nào."
            )
            ctk.CTkLabel(
                self.list_frame,
                text=empty_msg,
                text_color=MUTED,
                font=FONT_SMALL,
            ).pack(pady=36)
            return

        for note in self.notes:
            self._note_card(
                self.list_frame,
                note,
                selected=(note.id == self.selected_note_id),
            )

    def _select_filter(self, name: str):
        if name == self.active_filter:
            return
        self.active_filter = name
        self.selected_note_id = None
        self.header_title.configure(text=name)

        for fname, btn in self.nav_buttons.items():
            active = fname == name
            btn.configure(
                fg_color=SELECTED if active else "transparent",
                text_color=ACCENT if active else TEXT,
                font=("Segoe UI", 13, "bold" if active else "normal"),
            )
        self.refresh()

    def _select_note(self, note: Note):
        if self.selected_note_id == note.id:
            return
        self.selected_note_id = note.id
        self._render_list()
        self._show_detail(note)

    def _on_search_change(self, _event=None):
        if self._search_after_id is not None:
            self.after_cancel(self._search_after_id)
        self._search_after_id = self.after(200, self.refresh)

    def _toggle_mode(self):
        ctk.set_appearance_mode("dark" if self.mode_switch.get() else "light")

    def _handle_logout(self):
        AuthController.logout()
        self.on_logout()

    # ── CRUD Actions ────────────────────────────────────────────────────────
    def _open_create_dialog(self):
        def _save(title: str, label: str, content: str):
            ok, res = NoteController.create_note(self.user.id, title, label, content)
            if ok:
                if self.active_filter == "Thùng rác":
                    self._select_filter(FILTERS[0])
                self.refresh(select_note_id=res)
                return True, ""
            return False, res

        _NoteDialog(self, "Thêm ghi chú mới", on_save=_save)

    def _open_edit_dialog(self, note: Note):
        def _save(title: str, label: str, content: str):
            ok, err = NoteController.update_note(
                note.id, title, label, content, user_id=self.user.id
            )
            if ok:
                self.refresh(select_note_id=note.id)
                return True, ""
            return False, err

        _NoteDialog(self, "Chỉnh sửa ghi chú", note=note, on_save=_save)

    def _toggle_star(self, note: Note):
        ok, err = NoteController.toggle_star(note.id, user_id=self.user.id)
        if not ok:
            messagebox.showerror("Lỗi", err or "Không thể cập nhật đánh dấu.", parent=self.winfo_toplevel())
            return
        self.refresh(select_note_id=note.id)

    def _soft_delete(self, note: Note):
        ok, err = NoteController.delete_note(note.id, permanent=False, user_id=self.user.id)
        if not ok:
            messagebox.showerror("Lỗi", err or "Không thể xóa ghi chú.", parent=self.winfo_toplevel())
            return
        self.selected_note_id = None
        self.refresh()

    def _restore_note(self, note: Note):
        ok, err = NoteController.restore_note(note.id, user_id=self.user.id)
        if not ok:
            messagebox.showerror("Lỗi", err or "Không thể khôi phục ghi chú.", parent=self.winfo_toplevel())
            return
        self.selected_note_id = None
        self.refresh()

    def _hard_delete(self, note: Note):
        confirmed = messagebox.askyesno(
            "Xóa vĩnh viễn",
            f'Bạn có chắc chắn muốn xóa vĩnh viễn ghi chú "{note.title}"?\n'
            "Hành động này không thể hoàn tác.",
            parent=self.winfo_toplevel(),
        )
        if not confirmed:
            return
        ok, err = NoteController.delete_note(note.id, permanent=True, user_id=self.user.id)
        if not ok:
            messagebox.showerror("Lỗi", err or "Không thể xóa vĩnh viễn ghi chú.", parent=self.winfo_toplevel())
            return
        self.selected_note_id = None
        self.refresh()

    # ── Card ghi chú ────────────────────────────────────────────────────────
    def _note_card(self, parent, note: Note, selected: bool = False):
        card = ctk.CTkFrame(
            parent,
            corner_radius=7,
            cursor="hand2",
            fg_color=SELECTED if selected else SURFACE,
            border_width=1,
            border_color=ACCENT if selected else BORDER,
        )
        card.pack(fill="x", padx=2, pady=4)

        star = "★  " if note.starred else ""
        title_lbl = ctk.CTkLabel(
            card, text=star + note.title, anchor="w", text_color=TEXT, font=FONT_LABEL
        )
        title_lbl.pack(fill="x", padx=12, pady=(11, 2))

        preview = (note.content or "").replace("\n", " ")
        preview = preview[:42] + ("..." if len(preview) > 42 else "")
        preview_lbl = ctk.CTkLabel(
            card, text=preview or "(Không có nội dung)", anchor="w",
            text_color=MUTED, font=FONT_TINY,
        )
        preview_lbl.pack(fill="x", padx=12)

        bottom = ctk.CTkFrame(card, fg_color="transparent")
        bottom.pack(fill="x", padx=12, pady=(7, 10))
        pill = self._pill(bottom, note.label)
        pill.pack(side="left")
        date_lbl = ctk.CTkLabel(
            bottom, text=note.created[:10], text_color=MUTED, font=FONT_TINY
        )
        date_lbl.pack(side="right")

        # Gắn sự kiện click vào toàn bộ card và các widget con
        on_click = lambda _e, n=note: self._select_note(n)
        for widget in (card, title_lbl, preview_lbl, bottom, pill, date_lbl):
            widget.bind("<Button-1>", on_click)

    # ── Chi tiết ────────────────────────────────────────────────────────────
    def _show_detail(self, note: Note | None):
        for widget in self.detail.winfo_children():
            widget.destroy()

        if note is None:
            msg = (
                self._load_error
                if self._load_error
                else "Chọn một ghi chú để xem chi tiết\nhoặc bấm \"＋ Thêm ghi chú\" để tạo mới."
            )
            empty = ctk.CTkLabel(
                self.detail,
                text=msg,
                text_color=ERROR_COLOR if self._load_error else MUTED,
                font=FONT_BODY,
                justify="center",
                wraplength=420,
            )
            empty.grid(row=0, column=0, rowspan=4, sticky="nsew", padx=24, pady=24)
            return

        head = ctk.CTkFrame(self.detail, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(20, 8))
        head.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            head,
            text=note.title,
            anchor="w",
            text_color=TEXT,
            font=FONT_TITLE,
            wraplength=500,
            justify="left",
        ).grid(row=0, column=0, sticky="w")

        btns = ctk.CTkFrame(head, fg_color="transparent")
        btns.grid(row=1, column=0, sticky="w", pady=(12, 0))

        if note.deleted:
            self._small_btn(
                btns, "↺  Khôi phục", command=lambda n=note: self._restore_note(n)
            )
            self._small_btn(
                btns,
                "×  Xóa vĩnh viễn",
                danger=True,
                command=lambda n=note: self._hard_delete(n),
            )
        else:
            self._small_btn(
                btns, "✎  Sửa", command=lambda n=note: self._open_edit_dialog(n)
            )
            self._small_btn(
                btns,
                "★  Bỏ đánh dấu" if note.starred else "☆  Đánh dấu",
                command=lambda n=note: self._toggle_star(n),
            )
            self._small_btn(
                btns,
                "×  Xóa",
                danger=True,
                command=lambda n=note: self._soft_delete(n),
            )

        # Nhãn + ngày tạo
        meta = ctk.CTkFrame(self.detail, fg_color="transparent")
        meta.grid(row=1, column=0, sticky="w", padx=22, pady=(0, 12))
        self._pill(meta, note.label, size=12).pack(side="left")
        ctk.CTkLabel(
            meta, text="   " + note.created, text_color=MUTED, font=FONT_TINY
        ).pack(side="left")

        # Đường kẻ phân cách
        ctk.CTkFrame(self.detail, height=1, fg_color=BORDER).grid(
            row=2, column=0, sticky="ew", padx=22, pady=(0, 4)
        )

        # Nội dung
        box = ctk.CTkTextbox(
            self.detail,
            fg_color="transparent",
            text_color=TEXT,
            border_width=0,
            font=FONT_CONTENT,
            wrap="word",
        )
        box.grid(row=3, column=0, sticky="nsew", padx=14, pady=(4, 14))
        box.insert("1.0", note.content)
        box.configure(state="disabled")

    # ── Tiện ích UI ─────────────────────────────────────────────────────────
    def _pill(self, parent, label: str, size: int = 11):
        lb = LABELS.get(label, LABELS["Khác"])
        return ctk.CTkLabel(
            parent,
            text=label,
            corner_radius=5,
            height=22,
            fg_color=(lb[0], lb[2]),
            text_color=(lb[1], lb[3]),
            font=("Segoe UI", size, "bold"),
            padx=8,
        )

    def _small_btn(self, parent, text: str, danger: bool = False, command=None):
        width = max(76, len(text) * 8 + 20)
        ctk.CTkButton(
            parent,
            text=text,
            width=width,
            height=32,
            corner_radius=5,
            fg_color=DANGER_BUTTON if danger else NEUTRAL_BUTTON,
            text_color=DANGER_TEXT if danger else TEXT,
            hover_color=DANGER_HOVER if danger else NEUTRAL_HOVER,
            font=FONT_TINY,
            command=command,
        ).pack(side="left", padx=(0, 7))
