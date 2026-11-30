import os
import uuid
from datetime import datetime, timezone

from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from cordswitch import api, browser, vault
from cordswitch.widgets import FnWorker, MergedSlidingTabBar, make_circle_avatar

QSS = """
QMainWindow, QWidget#Root {
    background-color: #1B1D21;
    color: #E6E8EC;
    font-family: "Segoe UI";
    font-size: 13px;
}

QFrame#ContentPane {
    background-color: #202328;
    border: 1px solid #2D3038;
    border-top-left-radius: 0px;
    border-top-right-radius: 8px;
    border-bottom-left-radius: 8px;
    border-bottom-right-radius: 8px;
}

QLabel#BrandTitle {
    color: #FFFFFF;
    font-size: 14.5px;
    font-weight: 700;
}

QLabel#BrandSub {
    color: #848B98;
    font-size: 11px;
}

QLabel#BrandBadge {
    background-color: #23262E;
    color: #A5B4FC;
    border: 1px solid #323643;
    border-radius: 5px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#FieldLabel {
    color: #9AA0AC;
    font-size: 12px;
    font-weight: 600;
}

QLabel#HintLabel {
    color: #7D8490;
    font-size: 11.5px;
}

QLineEdit {
    background-color: #16181C;
    color: #F2F3F5;
    border: 1px solid #323640;
    border-radius: 6px;
    padding: 7px 10px;
    selection-background-color: #5865F2;
}

QLineEdit:focus {
    border: 1px solid #5865F2;
}

QComboBox {
    background-color: #16181C;
    color: #F2F3F5;
    border: 1px solid #323640;
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 20px;
}

QComboBox:hover, QComboBox:focus {
    border: 1px solid #5865F2;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border: none;
}

QComboBox::down-arrow {
    image: url(__CHEVRON_PATH__);
    width: 11px;
    height: 11px;
}

QComboBox QAbstractItemView {
    background-color: #1B1D22;
    color: #F2F3F5;
    border: 1px solid #323640;
    selection-background-color: #5865F2;
    outline: 0;
}

QPushButton {
    background-color: #2E3138;
    color: #F2F3F5;
    border: 1px solid #3B3F48;
    border-radius: 6px;
    padding: 7px 13px;
    font-weight: 600;
    outline: none;
}

QPushButton:hover {
    background-color: #383C45;
}

QPushButton:pressed {
    background-color: #272A30;
}

QPushButton:disabled {
    background-color: #24262B;
    color: #6B707B;
    border-color: #2B2E35;
}

QPushButton#BtnPrimary {
    background-color: #248046;
    border-color: #2C9653;
    color: #FFFFFF;
}

QPushButton#BtnPrimary:hover {
    background-color: #1E6D3B;
}

QPushButton#BtnBlurple {
    background-color: #5865F2;
    border-color: #6773F4;
    color: #FFFFFF;
}

QPushButton#BtnBlurple:hover {
    background-color: #4752C4;
}

QPushButton#BtnDanger {
    background-color: #B62B30;
    border-color: #CA363B;
    color: #FFFFFF;
}

QPushButton#BtnDanger:hover {
    background-color: #9A2327;
}

QFrame#StatusBox {
    background-color: #16181C;
    border: 1px solid #2D3038;
    border-radius: 7px;
}

QListWidget {
    background-color: #16181C;
    border: 1px solid #2D3038;
    border-radius: 7px;
    padding: 4px;
    outline: 0;
}

QListWidget::item {
    padding: 8px 10px;
    border-radius: 5px;
    margin-bottom: 2px;
}

QListWidget::item:selected {
    background-color: #2B2F3A;
    color: #FFFFFF;
}

QListWidget::item:hover:!selected {
    background-color: #1E2127;
}
"""


class MainWindow(QMainWindow):
    def __init__(self, base_dir: str):
        super().__init__()
        self._base_dir = base_dir
        self.setWindowTitle("CordSwitch")
        self.setFixedSize(566, 466)

        ico_path = os.path.join(base_dir, "assets", "app.ico")
        self._logo_path = os.path.join(base_dir, "assets", "logo.png")
        if os.path.isfile(ico_path):
            self.setWindowIcon(QIcon(ico_path))

        self.browsers = browser.find_browsers()
        self.accounts = vault.load_accounts()
        self.settings = vault.load_settings()
        self.sessions = []
        self.last_check = None
        self._threads = []

        self._build_ui()
        vault.enable_dark_titlebar(int(self.winId()))

        if self.settings.get("auto_paste", True):
            clip = api.clean_token(QApplication.clipboard().text())
            if api.TOKEN_RE.match(clip):
                self.ed_token.setText(clip)
                self._set_status("Token detected from clipboard.", "#8EA1E1")

    def _run_async(self, fn, on_ok, on_err, *args):
        th = QThread(self)
        wk = FnWorker(fn, *args)
        wk.moveToThread(th)
        th.started.connect(wk.run)

        def cleanup():
            th.quit()
            th.wait(500)
            if th in self._threads:
                self._threads.remove(th)

        wk.finished.connect(lambda res: (cleanup(), on_ok(res)))
        wk.failed.connect(lambda msg: (cleanup(), on_err(msg)))
        self._threads.append(th)
        th.start()

    def _build_ui(self):
        root = QWidget(objectName="Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 12, 14, 14)
        outer.setSpacing(10)

        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        lbl_logo = QLabel()
        lbl_logo.setFixedSize(28, 28)
        if os.path.isfile(self._logo_path):
            lbl_logo.setPixmap(QPixmap(self._logo_path).scaled(28, 28, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        hdr.addWidget(lbl_logo)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        brand_col.addWidget(QLabel("CordSwitch", objectName="BrandTitle"))
        brand_col.addWidget(QLabel("Discord Session & Profile Switcher", objectName="BrandSub"))
        hdr.addLayout(brand_col)
        hdr.addStretch()
        hdr.addWidget(QLabel("DPAPI Vault", objectName="BrandBadge"))
        outer.addLayout(hdr)

        tab_section = QGridLayout()
        tab_section.setContentsMargins(0, 0, 0, 0)
        tab_section.setSpacing(0)
        tab_section.setRowMinimumHeight(0, 34)
        tab_section.setRowStretch(1, 1)

        self.tab_bar = MergedSlidingTabBar([
            "Login",
            f"Accounts ({len(self.accounts)})",
            "Profile",
            "Sessions (0)",
        ])
        self.pane = QFrame(objectName="ContentPane")
        pane_lay = QVBoxLayout(self.pane)
        pane_lay.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        pane_lay.addWidget(self.stack)

        tab_section.addWidget(self.pane, 1, 0)
        tab_section.addWidget(self.tab_bar, 0, 0, 2, 1, Qt.AlignTop)
        outer.addLayout(tab_section, 1)
        self.tab_bar.raise_()

        self.tab_bar.currentChanged.connect(self.stack.setCurrentIndex)

        self._build_login_tab()
        self._build_accounts_tab()
        self._build_profile_tab()
        self._build_sessions_tab()

        self._refresh_accounts_list()
        self._refresh_sessions_list()

    def _build_login_tab(self):
        t_login = QWidget()
        lv = QVBoxLayout(t_login)
        lv.setContentsMargins(14, 14, 14, 14)
        lv.setSpacing(10)

        tok_hdr = QHBoxLayout()
        tok_hdr.addWidget(QLabel("Discord Token", objectName="FieldLabel"))
        tok_hdr.addStretch()
        self.lbl_uid_hint = QLabel("", objectName="HintLabel")
        tok_hdr.addWidget(self.lbl_uid_hint)
        lv.addLayout(tok_hdr)

        tok_row = QHBoxLayout()
        tok_row.setSpacing(6)
        self.ed_token = QLineEdit()
        self.ed_token.setEchoMode(QLineEdit.Password)
        self.ed_token.setFont(QFont("Consolas", 10))
        self.ed_token.setPlaceholderText("Paste token here...")
        self.ed_token.textChanged.connect(self._on_token_changed)
        self.ed_token.returnPressed.connect(self._on_login)
        tok_row.addWidget(self.ed_token, 1)

        self.btn_eye = QPushButton("Show")
        self.btn_eye.setFocusPolicy(Qt.NoFocus)
        self.btn_eye.setFixedWidth(74)
        self.btn_eye.clicked.connect(self._toggle_eye)
        tok_row.addWidget(self.btn_eye)

        self.btn_paste = QPushButton("Clipboard")
        self.btn_paste.setFocusPolicy(Qt.NoFocus)
        self.btn_paste.setFixedWidth(86)
        self.btn_paste.clicked.connect(self._paste_clipboard)
        tok_row.addWidget(self.btn_paste)
        lv.addLayout(tok_row)

        cfg_row = QHBoxLayout()
        cfg_row.setSpacing(10)

        b_col = QVBoxLayout()
        b_col.setSpacing(4)
        b_col.addWidget(QLabel("Browser", objectName="FieldLabel"))
        self.cb_browser = QComboBox()
        for b in self.browsers:
            self.cb_browser.addItem(b["name"], b)
        def_b = self.settings.get("default_browser", "")
        if def_b:
            idx = self.cb_browser.findText(def_b)
            if idx >= 0:
                self.cb_browser.setCurrentIndex(idx)
        b_col.addWidget(self.cb_browser)
        cfg_row.addLayout(b_col, 1)

        p_col = QVBoxLayout()
        p_col.setSpacing(4)
        p_col.addWidget(QLabel("Profile Mode", objectName="FieldLabel"))
        self.cb_profile = QComboBox()
        self.cb_profile.addItem("Multi-Session (isolated)", False)
        self.cb_profile.addItem("Account Profile (persistent)", True)
        if self.settings.get("persistent_profile", False):
            self.cb_profile.setCurrentIndex(1)
        p_col.addWidget(self.cb_profile)
        cfg_row.addLayout(p_col, 1)
        lv.addLayout(cfg_row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.btn_check = QPushButton("Verify Token")
        self.btn_check.setFocusPolicy(Qt.NoFocus)
        self.btn_check.setObjectName("BtnBlurple")
        self.btn_check.clicked.connect(self._on_check)
        btn_row.addWidget(self.btn_check)

        self.btn_save = QPushButton("Save")
        self.btn_save.setFocusPolicy(Qt.NoFocus)
        self.btn_save.clicked.connect(self._on_save_account)
        btn_row.addWidget(self.btn_save)

        btn_row.addStretch()

        self.btn_login = QPushButton("Launch Discord")
        self.btn_login.setFocusPolicy(Qt.NoFocus)
        self.btn_login.setObjectName("BtnPrimary")
        self.btn_login.setMinimumWidth(155)
        self.btn_login.clicked.connect(self._on_login)
        btn_row.addWidget(self.btn_login)
        lv.addLayout(btn_row)

        status_box = QFrame(objectName="StatusBox")
        sb_lay = QHBoxLayout(status_box)
        sb_lay.setContentsMargins(12, 10, 12, 10)
        sb_lay.setSpacing(12)

        self.lbl_avatar = QLabel()
        self.lbl_avatar.setFixedSize(44, 44)
        self.lbl_avatar.setPixmap(make_circle_avatar("", "C", 44))
        sb_lay.addWidget(self.lbl_avatar)

        sb_text = QVBoxLayout()
        sb_text.setSpacing(2)
        self.lbl_status_title = QLabel("Ready.")
        self.lbl_status_title.setStyleSheet("font-weight: 700; font-size: 13px; color: #E6E8EC;")
        self.lbl_status_sub = QLabel("Enter a token to verify details or launch a browser session.")
        self.lbl_status_sub.setStyleSheet("font-size: 11.5px; color: #8E94A0;")
        self.lbl_status_sub.setWordWrap(True)
        sb_text.addWidget(self.lbl_status_title)
        sb_text.addWidget(self.lbl_status_sub)
        sb_lay.addLayout(sb_text, 1)

        lv.addWidget(status_box)
        lv.addStretch()
        self.stack.addTab(t_login) if hasattr(self.stack, "addTab") else self.stack.addWidget(t_login)

    def _build_accounts_tab(self):
        t_acc = QWidget()
        av = QVBoxLayout(t_acc)
        av.setContentsMargins(14, 14, 14, 14)
        av.setSpacing(10)

        av_top = QHBoxLayout()
        av_top.addWidget(QLabel("Saved Accounts (DPAPI Encrypted)", objectName="FieldLabel"))
        av_top.addStretch()
        self.btn_check_all = QPushButton("Verify All")
        self.btn_check_all.setFocusPolicy(Qt.NoFocus)
        self.btn_check_all.clicked.connect(self._on_check_all)
        av_top.addWidget(self.btn_check_all)
        av.addLayout(av_top)

        self.lst_accounts = QListWidget()
        self.lst_accounts.itemDoubleClicked.connect(lambda _: self._on_account_login())
        av.addWidget(self.lst_accounts, 1)

        av_btns = QHBoxLayout()
        av_btns.setSpacing(8)
        b_acc_login = QPushButton("Launch")
        b_acc_login.setFocusPolicy(Qt.NoFocus)
        b_acc_login.setObjectName("BtnPrimary")
        b_acc_login.clicked.connect(self._on_account_login)
        b_acc_copy = QPushButton("Copy Token")
        b_acc_copy.setFocusPolicy(Qt.NoFocus)
        b_acc_copy.clicked.connect(self._on_account_copy)
        b_acc_del = QPushButton("Remove")
        b_acc_del.setFocusPolicy(Qt.NoFocus)
        b_acc_del.setObjectName("BtnDanger")
        b_acc_del.clicked.connect(self._on_account_delete)
        av_btns.addWidget(b_acc_login, 1)
        av_btns.addWidget(b_acc_copy)
        av_btns.addWidget(b_acc_del)
        av.addLayout(av_btns)
        self.stack.addWidget(t_acc)

    def _build_profile_tab(self):
        t_prof = QWidget()
        pv = QVBoxLayout(t_prof)
        pv.setContentsMargins(14, 14, 14, 14)
        pv.setSpacing(9)

        top_row = QHBoxLayout()
        self.lbl_prof_summary = QLabel("Uses the token currently entered in Login.", objectName="HintLabel")
        top_row.addWidget(self.lbl_prof_summary, 1)
        self.btn_prof_load = QPushButton("Load Info")
        self.btn_prof_load.setFocusPolicy(Qt.NoFocus)
        self.btn_prof_load.clicked.connect(self._on_load_profile)
        top_row.addWidget(self.btn_prof_load)
        pv.addLayout(top_row)

        disp_row = QHBoxLayout()
        disp_row.setSpacing(6)
        self.ed_disp_name = QLineEdit()
        self.ed_disp_name.setPlaceholderText("New Display Name (global_name)...")
        disp_row.addWidget(self.ed_disp_name, 1)
        self.btn_set_disp = QPushButton("Set Display Name")
        self.btn_set_disp.setFocusPolicy(Qt.NoFocus)
        self.btn_set_disp.setObjectName("BtnBlurple")
        self.btn_set_disp.setFixedWidth(135)
        self.btn_set_disp.clicked.connect(self._on_set_display_name)
        disp_row.addWidget(self.btn_set_disp)
        pv.addLayout(disp_row)

        user_row = QHBoxLayout()
        user_row.setSpacing(6)
        self.ed_username = QLineEdit()
        self.ed_username.setPlaceholderText("New @username...")
        user_row.addWidget(self.ed_username, 1)
        self.ed_password = QLineEdit()
        self.ed_password.setEchoMode(QLineEdit.Password)
        self.ed_password.setPlaceholderText("Password (req. for @user)")
        self.ed_password.setFixedWidth(155)
        user_row.addWidget(self.ed_password)
        self.btn_set_user = QPushButton("Set Username")
        self.btn_set_user.setFocusPolicy(Qt.NoFocus)
        self.btn_set_user.setFixedWidth(115)
        self.btn_set_user.clicked.connect(self._on_set_username)
        user_row.addWidget(self.btn_set_user)
        pv.addLayout(user_row)

        bio_row = QHBoxLayout()
        bio_row.setSpacing(6)
        self.ed_bio = QLineEdit()
        self.ed_bio.setPlaceholderText("Bio / About Me...")
        bio_row.addWidget(self.ed_bio, 1)
        self.ed_pronouns = QLineEdit()
        self.ed_pronouns.setPlaceholderText("Pronouns")
        self.ed_pronouns.setFixedWidth(100)
        bio_row.addWidget(self.ed_pronouns)
        self.btn_set_bio = QPushButton("Set Bio")
        self.btn_set_bio.setFocusPolicy(Qt.NoFocus)
        self.btn_set_bio.setFixedWidth(115)
        self.btn_set_bio.clicked.connect(self._on_set_bio)
        bio_row.addWidget(self.btn_set_bio)
        pv.addLayout(bio_row)

        st_row = QHBoxLayout()
        st_row.setSpacing(6)
        self.cb_presence = QComboBox()
        self.cb_presence.addItem("Online", "online")
        self.cb_presence.addItem("Idle", "idle")
        self.cb_presence.addItem("Do Not Disturb", "dnd")
        self.cb_presence.addItem("Invisible", "invisible")
        self.cb_presence.setFixedWidth(130)
        st_row.addWidget(self.cb_presence)
        self.ed_custom_status = QLineEdit()
        self.ed_custom_status.setPlaceholderText("Custom status text (leave blank to clear)...")
        st_row.addWidget(self.ed_custom_status, 1)
        self.btn_set_status = QPushButton("Set Status")
        self.btn_set_status.setFocusPolicy(Qt.NoFocus)
        self.btn_set_status.setFixedWidth(115)
        self.btn_set_status.clicked.connect(self._on_set_presence)
        st_row.addWidget(self.btn_set_status)
        pv.addLayout(st_row)

        av_row = QHBoxLayout()
        av_row.setSpacing(8)
        self.btn_set_avatar = QPushButton("Change Avatar...")
        self.btn_set_avatar.setFocusPolicy(Qt.NoFocus)
        self.btn_set_avatar.clicked.connect(self._on_change_avatar)
        av_row.addWidget(self.btn_set_avatar)
        self.lbl_prof_result = QLabel("", objectName="HintLabel")
        av_row.addWidget(self.lbl_prof_result, 1)
        pv.addLayout(av_row)

        pv.addStretch()
        self.stack.addWidget(t_prof)

    def _build_sessions_tab(self):
        t_sess = QWidget()
        sv = QVBoxLayout(t_sess)
        sv.setContentsMargins(14, 14, 14, 14)
        sv.setSpacing(10)

        sv_top = QHBoxLayout()
        sv_top.addWidget(QLabel("Active Browser Sessions", objectName="FieldLabel"))
        sv_top.addStretch()
        b_open_dir = QPushButton("Data Folder")
        b_open_dir.setFocusPolicy(Qt.NoFocus)
        b_open_dir.clicked.connect(lambda: os.startfile(str(vault.APP_DIR)))
        b_clean_tmp = QPushButton("Clean Temp")
        b_clean_tmp.setFocusPolicy(Qt.NoFocus)
        b_clean_tmp.clicked.connect(self._on_clean_temp)
        sv_top.addWidget(b_open_dir)
        sv_top.addWidget(b_clean_tmp)
        sv.addLayout(sv_top)

        self.lst_sessions = QListWidget()
        sv.addWidget(self.lst_sessions, 1)

        sv_btns = QHBoxLayout()
        b_kill_one = QPushButton("Terminate Selected")
        b_kill_one.setFocusPolicy(Qt.NoFocus)
        b_kill_one.clicked.connect(self._on_kill_selected)
        b_kill_all = QPushButton("Terminate All")
        b_kill_all.setFocusPolicy(Qt.NoFocus)
        b_kill_all.setObjectName("BtnDanger")
        b_kill_all.clicked.connect(self._on_kill_all)
        b_ref_sess = QPushButton("Refresh")
        b_ref_sess.setFocusPolicy(Qt.NoFocus)
        b_ref_sess.clicked.connect(self._refresh_sessions_list)
        sv_btns.addWidget(b_kill_one)
        sv_btns.addWidget(b_kill_all)
        sv_btns.addStretch()
        sv_btns.addWidget(b_ref_sess)
        sv.addLayout(sv_btns)
        self.stack.addWidget(t_sess)

    def _set_status(self, title: str, color: str = "#E6E8EC", sub: str = "", avatar_path: str = "", letter: str = "C"):
        self.lbl_status_title.setText(title)
        self.lbl_status_title.setStyleSheet(f"font-weight: 700; font-size: 13px; color: {color};")
        self.lbl_status_sub.setText(sub if sub else " ")
        self.lbl_avatar.setPixmap(make_circle_avatar(avatar_path, letter, 44))

    def _set_prof_msg(self, text: str, color: str = "#8E94A0"):
        self.lbl_prof_result.setText(text)
        self.lbl_prof_result.setStyleSheet(f"font-size: 11.5px; color: {color};")

    def _toggle_eye(self):
        hidden = self.ed_token.echoMode() == QLineEdit.Password
        self.ed_token.setEchoMode(QLineEdit.Normal if hidden else QLineEdit.Password)
        self.btn_eye.setText("Hide" if hidden else "Show")

    def _paste_clipboard(self):
        t = api.clean_token(QApplication.clipboard().text())
        if t:
            self.ed_token.setText(t)

    def _on_token_changed(self, text: str):
        t = api.clean_token(text)
        if not t:
            self.lbl_uid_hint.setText("")
            return
        uid = api.decode_user_id(t)
        if api.TOKEN_RE.match(t):
            self.lbl_uid_hint.setStyleSheet("color: #3BA55D; font-size: 11.5px; font-weight: 600;")
            self.lbl_uid_hint.setText(f"Format OK  •  ID: {uid}" if uid else "Format OK (MFA)")
        else:
            self.lbl_uid_hint.setStyleSheet("color: #FAA61A; font-size: 11.5px;")
            self.lbl_uid_hint.setText("Invalid format")

    def _on_check(self):
        t = api.clean_token(self.ed_token.text())
        if not api.TOKEN_RE.match(t):
            self._set_status("Invalid token format", "#FAA61A", "Expected 3 dot-separated segments or mfa.*")
            return

        self.btn_check.setEnabled(False)
        self._set_status("Verifying token via Discord API...", "#E6E8EC", "Please wait.")

        def done(res):
            self.btn_check.setEnabled(True)
            self.last_check = res
            if res.get("status") == "OK":
                disp = res.get("global_name") or res.get("username")
                mfa = "2FA On" if res.get("mfa_enabled") else "2FA Off"
                ver = "Verified" if res.get("verified") else "Unverified"
                nitro = api.nitro_label(res.get("premium_type", 0))
                self._set_status(
                    f"{disp} (@{res['username']})",
                    "#3BA55D",
                    f"ID: {res['id']}  •  {mfa}  •  {ver}  •  {nitro}",
                    res.get("avatar_path", ""),
                    disp,
                )
            elif res.get("status") == "BAD":
                self._set_status("Invalid token (HTTP 401)", "#ED4245", res.get("error", ""))
            else:
                self._set_status("Verification failed", "#FAA61A", res.get("error", ""))

        def err(msg):
            self.btn_check.setEnabled(True)
            self._set_status("Verification error", "#ED4245", msg)

        self._run_async(api.check_discord_token, done, err, t)

    def _on_save_account(self):
        t = api.clean_token(self.ed_token.text())
        if not api.TOKEN_RE.match(t):
            self._set_status("Invalid token format", "#FAA61A", "Enter a valid token first.")
            return

        self.btn_save.setEnabled(False)
        self._set_status("Saving account...", "#E6E8EC", "Checking token before encrypting.")

        def work():
            info = api.check_discord_token(t)
            if info.get("status") == "BAD":
                return {"ok": False, "error": "Invalid token (401) - not saved."}
            uid = info.get("id") or api.decode_user_id(t) or uuid.uuid4().hex[:10]
            enc = vault.dpapi_protect(t)
            existing = next((a for a in self.accounts if a.get("id") == uid), None)
            entry = existing if existing else {"id": uid}
            entry["encrypted_token"] = enc
            entry["username"] = info.get("username") or entry.get("username") or f"user_{uid}"
            entry["global_name"] = info.get("global_name") or ""
            entry["avatar"] = info.get("avatar") or ""
            entry["mfa_enabled"] = bool(info.get("mfa_enabled"))
            entry["verified"] = bool(info.get("verified"))
            entry["premium_type"] = int(info.get("premium_type") or 0)
            entry["last_used"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            if not existing:
                self.accounts.insert(0, entry)
            vault.save_accounts(self.accounts)
            return {"ok": True, "entry": entry, "info": info}

        def done(res):
            self.btn_save.setEnabled(True)
            if not res.get("ok"):
                self._set_status("Not saved", "#ED4245", res.get("error", ""))
                return
            entry = res["entry"]
            info = res["info"]
            self._refresh_accounts_list()
            disp = entry.get("global_name") or ("@" + entry.get("username", ""))
            self._set_status(
                f"Saved: {disp}",
                "#3BA55D",
                "Stored locally with Windows DPAPI encryption.",
                info.get("avatar_path", ""),
                disp,
            )

        def err(msg):
            self.btn_save.setEnabled(True)
            self._set_status("Save failed", "#ED4245", msg)

        self._run_async(work, done, err)

    def _on_login(self):
        t = api.clean_token(self.ed_token.text())
        if not api.TOKEN_RE.match(t):
            self._set_status("Invalid token format", "#FAA61A", "Token must contain 3 dot-separated parts.")
            return
        uid = (self.last_check or {}).get("id") or api.decode_user_id(t)
        lbl = ""
        if self.last_check and self.last_check.get("status") == "OK":
            lbl = self.last_check.get("global_name") or ("@" + self.last_check.get("username", ""))
        self._launch(t, uid, lbl)

    def _launch(self, token: str, uid: str, label: str):
        br = self.cb_browser.currentData()
        if not br:
            self._set_status("No browser detected", "#ED4245", "Please install Chrome, Edge, Brave, or Opera.")
            return

        persistent = bool(self.cb_profile.currentData())
        self.settings["default_browser"] = br["name"]
        self.settings["persistent_profile"] = persistent
        vault.save_settings(self.settings)

        self.btn_login.setEnabled(False)
        self._set_status(f"Launching {br['name']}...", "#E6E8EC", "Connecting DevTools and injecting session token.")

        def done(sess):
            self.btn_login.setEnabled(True)
            self.sessions.insert(0, sess)
            self._refresh_sessions_list()
            self._set_status(
                f"Logged in ({sess['browser']})",
                "#3BA55D",
                f"{sess['label']}  •  PID {sess['pid']}  •  Loading Discord.",
            )

        def err(msg):
            self.btn_login.setEnabled(True)
            self._set_status("Launch failed", "#ED4245", msg)

        self._run_async(browser.launch_browser_with_token, done, err, br, token, persistent, uid, label)

    def _refresh_accounts_list(self):
        self.lst_accounts.clear()
        self.tab_bar.setTabText(1, f"Accounts ({len(self.accounts)})")
        for acc in self.accounts:
            disp = acc.get("global_name") or acc.get("username") or "Discord Account"
            mfa = " [2FA]" if acc.get("mfa_enabled") else ""
            nitro = f" • {api.nitro_label(acc.get('premium_type', 0))}" if acc.get("premium_type", 0) > 0 else ""
            txt = f"{disp}  (@{acc.get('username', '')})  —  ID: {acc.get('id', '')}{mfa}{nitro}"
            item = QListWidgetItem(txt)
            av_path = api.get_avatar_path(acc.get("id", ""), acc.get("avatar", "")) if acc.get("avatar") else ""
            item.setIcon(QIcon(make_circle_avatar(av_path, disp, 32)))
            item.setData(Qt.UserRole, acc.get("id"))
            self.lst_accounts.addItem(item)

    def _selected_account(self):
        it = self.lst_accounts.currentItem()
        if not it:
            return None
        uid = it.data(Qt.UserRole)
        return next((a for a in self.accounts if a.get("id") == uid), None)

    def _on_account_login(self):
        acc = self._selected_account()
        if not acc:
            return
        try:
            tok = vault.dpapi_unprotect(acc["encrypted_token"])
        except Exception as ex:
            self._set_status("Decryption failed", "#ED4245", str(ex))
            self.tab_bar.setCurrentIndex(0)
            return
        self.ed_token.setText(tok)
        lbl = acc.get("global_name") or ("@" + acc.get("username", ""))
        self.tab_bar.setCurrentIndex(0)
        self._launch(tok, acc.get("id", ""), lbl)

    def _on_account_copy(self):
        acc = self._selected_account()
        if not acc:
            return
        try:
            tok = vault.dpapi_unprotect(acc["encrypted_token"])
            QApplication.clipboard().setText(tok)
            self._set_status("Token copied to clipboard", "#8EA1E1", "@" + acc.get("username", ""))
        except Exception as ex:
            self._set_status("Copy failed", "#ED4245", str(ex))

    def _on_account_delete(self):
        acc = self._selected_account()
        if not acc:
            return
        self.accounts = [a for a in self.accounts if a.get("id") != acc.get("id")]
        vault.save_accounts(self.accounts)
        self._refresh_accounts_list()

    def _on_check_all(self):
        if not self.accounts:
            return
        self.btn_check_all.setEnabled(False)

        def work():
            ok_cnt = 0
            for a in self.accounts:
                try:
                    tok = vault.dpapi_unprotect(a["encrypted_token"])
                    res = api.check_discord_token(tok)
                    if res.get("status") == "OK":
                        a["username"] = res["username"]
                        a["global_name"] = res["global_name"]
                        a["avatar"] = res["avatar"]
                        a["mfa_enabled"] = res["mfa_enabled"]
                        a["verified"] = res["verified"]
                        a["premium_type"] = res["premium_type"]
                        ok_cnt += 1
                except Exception:
                    pass
            vault.save_accounts(self.accounts)
            return ok_cnt

        def done(cnt):
            self.btn_check_all.setEnabled(True)
            self._refresh_accounts_list()
            self._set_status(f"{cnt} of {len(self.accounts)} accounts valid", "#3BA55D")

        def err(_):
            self.btn_check_all.setEnabled(True)

        self._run_async(work, done, err)

    def _require_token_for_profile(self):
        t = api.clean_token(self.ed_token.text())
        if not api.TOKEN_RE.match(t):
            self._set_prof_msg("Enter a valid token in the Login tab first.", "#FAA61A")
            return None
        return t

    def _on_load_profile(self):
        t = self._require_token_for_profile()
        if not t:
            return
        self.btn_prof_load.setEnabled(False)
        self._set_prof_msg("Loading profile summary...", "#E6E8EC")

        def done(res):
            self.btn_prof_load.setEnabled(True)
            if not res.get("ok"):
                self._set_prof_msg(res.get("error", "Failed"), "#ED4245")
                return
            info = res["info"]
            self.ed_disp_name.setText(info.get("global_name", ""))
            self.ed_username.setText(info.get("username", ""))
            self.ed_bio.setText(info.get("bio", ""))
            self.lbl_prof_summary.setText(
                f"@{info['username']}  •  Servers: {info.get('guilds_count', 0)}  •  Friends: {info.get('friends_count', 0)}"
            )
            self._set_prof_msg("Profile loaded.", "#3BA55D")

        def err(msg):
            self.btn_prof_load.setEnabled(True)
            self._set_prof_msg(msg, "#ED4245")

        self._run_async(api.fetch_account_summary, done, err, t)

    def _on_set_display_name(self):
        t = self._require_token_for_profile()
        if not t:
            return
        self.btn_set_disp.setEnabled(False)
        self._run_async(
            api.update_display_name,
            lambda r: (
                self.btn_set_disp.setEnabled(True),
                self._set_prof_msg("Display name updated." if r.get("ok") else r.get("error", "Error"), "#3BA55D" if r.get("ok") else "#ED4245"),
            ),
            lambda m: (self.btn_set_disp.setEnabled(True), self._set_prof_msg(m, "#ED4245")),
            t,
            self.ed_disp_name.text(),
        )

    def _on_set_username(self):
        t = self._require_token_for_profile()
        if not t:
            return
        if not self.ed_username.text().strip():
            self._set_prof_msg("Enter a new username.", "#FAA61A")
            return
        self.btn_set_user.setEnabled(False)
        self._run_async(
            api.update_username,
            lambda r: (
                self.btn_set_user.setEnabled(True),
                self._set_prof_msg("Username updated." if r.get("ok") else r.get("error", "Error"), "#3BA55D" if r.get("ok") else "#ED4245"),
            ),
            lambda m: (self.btn_set_user.setEnabled(True), self._set_prof_msg(m, "#ED4245")),
            t,
            self.ed_username.text(),
            self.ed_password.text(),
        )

    def _on_set_bio(self):
        t = self._require_token_for_profile()
        if not t:
            return
        self.btn_set_bio.setEnabled(False)
        self._run_async(
            api.update_profile_bio,
            lambda r: (
                self.btn_set_bio.setEnabled(True),
                self._set_prof_msg("Bio updated." if r.get("ok") else r.get("error", "Error"), "#3BA55D" if r.get("ok") else "#ED4245"),
            ),
            lambda m: (self.btn_set_bio.setEnabled(True), self._set_prof_msg(m, "#ED4245")),
            t,
            self.ed_bio.text(),
            self.ed_pronouns.text(),
        )

    def _on_set_presence(self):
        t = self._require_token_for_profile()
        if not t:
            return
        self.btn_set_status.setEnabled(False)
        self._run_async(
            api.update_presence_status,
            lambda r: (
                self.btn_set_status.setEnabled(True),
                self._set_prof_msg("Status updated." if r.get("ok") else r.get("error", "Error"), "#3BA55D" if r.get("ok") else "#ED4245"),
            ),
            lambda m: (self.btn_set_status.setEnabled(True), self._set_prof_msg(m, "#ED4245")),
            t,
            self.cb_presence.currentData(),
            self.ed_custom_status.text(),
        )

    def _on_change_avatar(self):
        t = self._require_token_for_profile()
        if not t:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Select Avatar Image", "", "Images (*.png *.jpg *.jpeg *.gif)")
        if not path:
            return
        self.btn_set_avatar.setEnabled(False)
        self._set_prof_msg("Uploading avatar...", "#E6E8EC")
        self._run_async(
            api.update_avatar_file,
            lambda r: (
                self.btn_set_avatar.setEnabled(True),
                self._set_prof_msg("Avatar updated." if r.get("ok") else r.get("error", "Error"), "#3BA55D" if r.get("ok") else "#ED4245"),
            ),
            lambda m: (self.btn_set_avatar.setEnabled(True), self._set_prof_msg(m, "#ED4245")),
            t,
            path,
        )

    def _refresh_sessions_list(self):
        self.lst_sessions.clear()
        alive_cnt = 0
        for s in self.sessions:
            alive = browser.is_pid_alive(s["pid"])
            if alive:
                alive_cnt += 1
            st = "Active" if alive else "Exited"
            mode = "Multi-Session" if s["is_temp"] else "Account Profile"
            it = QListWidgetItem(f"[{st}]  {s['label']}  ({s['browser']}, PID {s['pid']}, {s['started_at']}, {mode})")
            it.setData(Qt.UserRole, s["pid"])
            self.lst_sessions.addItem(it)
        self.tab_bar.setTabText(3, f"Sessions ({alive_cnt})")

    def _on_kill_selected(self):
        it = self.lst_sessions.currentItem()
        if not it:
            return
        browser.kill_pid(int(it.data(Qt.UserRole)))
        self._refresh_sessions_list()

    def _on_kill_all(self):
        for s in self.sessions:
            browser.kill_pid(s["pid"])
        self._refresh_sessions_list()

    def _on_clean_temp(self):
        removed = browser.clean_temp_sessions(self.sessions)
        self._set_status("Temp sessions cleaned", "#8EA1E1", f"Removed {removed} unused session folder(s).")
