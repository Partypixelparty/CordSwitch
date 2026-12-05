from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from cordswitch import api


class AccountOptionsDialog(QDialog):
    def __init__(self, acc: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Options - {acc.get('global_name') or acc.get('username') or acc.get('id')}")
        self.setMinimumWidth(420)
        self.setStyleSheet("QDialog { background-color: #1B1D21; color: #E6E8EC; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(8)

        self.ed_tags = QLineEdit(", ".join(acc.get("tags") or []))
        self.ed_tags.setPlaceholderText("e.g. main, alt, dev")
        form.addRow(QLabel("Tags", objectName="FieldLabel"), self.ed_tags)

        self.ed_proxy = QLineEdit(acc.get("proxy") or "")
        self.ed_proxy.setPlaceholderText("socks5://127.0.0.1:9050 or http://host:port")
        form.addRow(QLabel("Proxy", objectName="FieldLabel"), self.ed_proxy)

        self.ed_start_url = QLineEdit(acc.get("start_url") or "")
        self.ed_start_url.setPlaceholderText("discord.com/channels/...")
        form.addRow(QLabel("Start URL", objectName="FieldLabel"), self.ed_start_url)

        self.ed_note = QLineEdit(acc.get("note") or "")
        self.ed_note.setPlaceholderText("Short note...")
        form.addRow(QLabel("Note", objectName="FieldLabel"), self.ed_note)

        self.chk_incognito = QCheckBox("Always launch this account in incognito")
        self.chk_incognito.setChecked(bool(acc.get("incognito", False)))
        self.chk_incognito.setStyleSheet("color: #E6E8EC;")
        form.addRow("", self.chk_incognito)

        root.addLayout(form)

        row = QHBoxLayout()
        row.addStretch()
        b_cancel = QPushButton("Cancel")
        b_cancel.clicked.connect(self.reject)
        b_save = QPushButton("Save")
        b_save.setObjectName("BtnPrimary")
        b_save.clicked.connect(self.accept)
        row.addWidget(b_cancel)
        row.addWidget(b_save)
        root.addLayout(row)

    def values(self) -> dict:
        tags = [t.strip() for t in self.ed_tags.text().split(",") if t.strip()]
        return {
            "tags": tags,
            "proxy": self.ed_proxy.text().strip(),
            "start_url": self.ed_start_url.text().strip(),
            "note": self.ed_note.text().strip(),
            "incognito": self.chk_incognito.isChecked(),
        }


class LaunchOptionsDialog(QDialog):
    def __init__(self, settings: dict, runtime_proxy: str, runtime_url: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Launch & App Options")
        self.setMinimumWidth(430)
        self.setStyleSheet("QDialog { background-color: #1B1D21; color: #E6E8EC; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(8)

        self.ed_proxy = QLineEdit(runtime_proxy)
        self.ed_proxy.setPlaceholderText("Optional: socks5://127.0.0.1:9050 or http://host:port")
        form.addRow(QLabel("Proxy", objectName="FieldLabel"), self.ed_proxy)

        self.ed_start_url = QLineEdit(runtime_url or settings.get("default_start_url", ""))
        self.ed_start_url.setPlaceholderText("Optional: discord.com/channels/...")
        form.addRow(QLabel("Start URL", objectName="FieldLabel"), self.ed_start_url)

        self.chk_incognito = QCheckBox("Launch browser in incognito mode")
        self.chk_incognito.setChecked(bool(settings.get("incognito", False)))
        self.chk_incognito.setStyleSheet("color: #E6E8EC;")
        form.addRow("", self.chk_incognito)

        self.chk_auto_paste = QCheckBox("Auto-detect tokens from clipboard")
        self.chk_auto_paste.setChecked(bool(settings.get("auto_paste", True)))
        self.chk_auto_paste.setStyleSheet("color: #E6E8EC;")
        form.addRow("", self.chk_auto_paste)

        self.chk_auto_clean = QCheckBox("Auto-clean closed temporary session folders")
        self.chk_auto_clean.setChecked(bool(settings.get("auto_clean_temp", True)))
        self.chk_auto_clean.setStyleSheet("color: #E6E8EC;")
        form.addRow("", self.chk_auto_clean)

        root.addLayout(form)

        row = QHBoxLayout()
        row.addStretch()
        b_cancel = QPushButton("Cancel")
        b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton("Apply")
        b_ok.setObjectName("BtnPrimary")
        b_ok.clicked.connect(self.accept)
        row.addWidget(b_cancel)
        row.addWidget(b_ok)
        root.addLayout(row)


class BackupPasswordDialog(QDialog):
    def __init__(self, title: str, prompt: str, confirm: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(380)
        self.setStyleSheet("QDialog { background-color: #1B1D21; color: #E6E8EC; }")
        self._confirm = confirm

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(9)

        lbl = QLabel(prompt, objectName="HintLabel")
        lbl.setWordWrap(True)
        root.addWidget(lbl)

        self.ed_pw = QLineEdit()
        self.ed_pw.setEchoMode(QLineEdit.Password)
        self.ed_pw.setPlaceholderText("Password")
        root.addWidget(self.ed_pw)

        self.ed_pw2 = None
        if confirm:
            self.ed_pw2 = QLineEdit()
            self.ed_pw2.setEchoMode(QLineEdit.Password)
            self.ed_pw2.setPlaceholderText("Confirm password")
            root.addWidget(self.ed_pw2)

        self.lbl_err = QLabel("")
        self.lbl_err.setStyleSheet("color: #ED4245; font-size: 11.5px;")
        self.lbl_err.hide()
        root.addWidget(self.lbl_err)

        row = QHBoxLayout()
        row.addStretch()
        b_cancel = QPushButton("Cancel")
        b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton("Continue")
        b_ok.setObjectName("BtnBlurple")
        b_ok.clicked.connect(self._on_ok)
        row.addWidget(b_cancel)
        row.addWidget(b_ok)
        root.addLayout(row)

    def _on_ok(self):
        pw = self.ed_pw.text()
        if len(pw) < 4:
            self.lbl_err.setText("Password must be at least 4 characters.")
            self.lbl_err.show()
            return
        if self._confirm and self.ed_pw2 is not None and pw != self.ed_pw2.text():
            self.lbl_err.setText("Passwords do not match.")
            self.lbl_err.show()
            return
        self.accept()

    def password(self) -> str:
        return self.ed_pw.text()


class InspectorDialog(QDialog):
    def __init__(self, token: str, info: dict, nitro: dict, guilds: list, run_async_fn, parent=None):
        super().__init__(parent)
        self.token = token
        self.guilds = list(guilds)
        self._run_async = run_async_fn

        disp = info.get("global_name") or info.get("username") or info.get("id", "")
        self.setWindowTitle(f"Inspector - {disp}")
        self.resize(500, 420)
        self.setStyleSheet("QDialog { background-color: #1B1D21; color: #E6E8EC; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(9)

        uid = info.get("id", "")
        created = api.snowflake_created_str(uid)
        age = api.account_age_label(uid)
        mfa = "2FA On" if info.get("mfa_enabled") else "2FA Off"
        ver = "Verified" if info.get("verified") else "Unverified"
        n_lbl = api.nitro_label(info.get("premium_type", 0))
        email = info.get("email") or "Hidden"
        sub = nitro.get("subscription", "None")
        end_txt = f" (ends {nitro['period_end']})" if nitro.get("period_end") else ""

        lbl_head = QLabel(f"{disp} (@{info.get('username', '')})  •  ID {uid}", objectName="BrandTitle")
        root.addWidget(lbl_head)

        lbl_meta = QLabel(
            f"Created: {created} ({age})  •  {ver}  •  {mfa}  •  Email: {email}\n"
            f"Nitro: {n_lbl}  •  Boosts used: {nitro.get('boosts', 0)}  •  Billing: {sub}{end_txt}",
            objectName="HintLabel",
        )
        lbl_meta.setWordWrap(True)
        root.addWidget(lbl_meta)

        top = QHBoxLayout()
        self.lbl_count = QLabel(f"Servers ({len(self.guilds)})", objectName="FieldLabel")
        top.addWidget(self.lbl_count)
        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("Filter servers...")
        self.ed_search.textChanged.connect(self._render)
        top.addWidget(self.ed_search, 1)
        self.btn_leave = QPushButton("Leave Server")
        self.btn_leave.setObjectName("BtnDanger")
        self.btn_leave.clicked.connect(self._on_leave)
        top.addWidget(self.btn_leave)
        root.addLayout(top)

        self.lst = QListWidget()
        root.addWidget(self.lst, 1)

        self.lbl_msg = QLabel("", objectName="HintLabel")
        root.addWidget(self.lbl_msg)
        self._render()

    def _render(self):
        self.lst.clear()
        q = self.ed_search.text().strip().lower()
        shown = [g for g in self.guilds if not q or q in g["name"].lower() or q in g["id"]]
        self.lbl_count.setText(f"Servers ({len(shown)}/{len(self.guilds)})")
        for g in shown:
            mc = f" · ~{g['member_count']} members" if g.get("member_count") else ""
            owner = " [Owner]" if g.get("owner") else ""
            it = QListWidgetItem(f"{g['name']}{owner}  ({g['id']}{mc})")
            it.setData(Qt.UserRole, g)
            self.lst.addItem(it)

    def _on_leave(self):
        it = self.lst.currentItem()
        if not it:
            return
        g = it.data(Qt.UserRole)
        if g.get("owner"):
            self.lbl_msg.setText("Cannot leave a server you own.")
            return
        if QMessageBox.question(self, "Leave Server", f"Leave '{g['name']}'?") != QMessageBox.Yes:
            return
        self.btn_leave.setEnabled(False)

        def done(res):
            self.btn_leave.setEnabled(True)
            if res.get("ok"):
                self.guilds = [x for x in self.guilds if x["id"] != g["id"]]
                self._render()
                self.lbl_msg.setText(f"Left '{g['name']}'.")
            else:
                self.lbl_msg.setText(res.get("error", "Failed to leave server."))

        self._run_async(
            api.leave_guild,
            done,
            lambda e: (self.btn_leave.setEnabled(True), self.lbl_msg.setText(e)),
            self.token,
            g["id"],
        )
