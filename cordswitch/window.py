import os
import threading
import uuid
from datetime import datetime, timezone

from PySide6.QtCore import Qt, QThread, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from cordswitch import api, browser, remote_auth, vault
from cordswitch.dialogs import (
    AccountOptionsDialog,
    BackupPasswordDialog,
    InspectorDialog,
    LaunchOptionsDialog,
)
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

QLineEdit, QTextEdit {
    background-color: #16181C;
    color: #F2F3F5;
    border: 1px solid #323640;
    border-radius: 6px;
    padding: 6px 9px;
    selection-background-color: #5865F2;
}

QLineEdit:focus, QTextEdit:focus {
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

QComboBox QAbstractItemView, QMenu {
    background-color: #1B1D22;
    color: #F2F3F5;
    border: 1px solid #323640;
    selection-background-color: #5865F2;
    outline: 0;
}

QMenu::item {
    padding: 6px 14px;
}

QMenu::item:selected {
    background-color: #5865F2;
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

QPushButton#SubTab {
    background-color: #262930;
    color: #9AA0AC;
    border: 1px solid #323640;
    border-radius: 5px;
    padding: 4px 10px;
    font-size: 12px;
}

QPushButton#SubTab:hover {
    color: #F2F3F5;
    background-color: #30343D;
}

QPushButton#SubTab[active="true"] {
    background-color: #5865F2;
    border-color: #6773F4;
    color: #FFFFFF;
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
    padding: 7px 10px;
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
        self._runtime_proxy = ""
        self._runtime_url = self.settings.get("default_start_url", "")
        self._mfa_ticket = ""
        self._qr_thread = None
        self._qr_remaining = 0
        self._interactive_stop = None

        self._build_ui()
        vault.enable_dark_titlebar(int(self.winId()))

        self._qr_timer = QTimer(self)
        self._qr_timer.setInterval(1000)
        self._qr_timer.timeout.connect(self._on_qr_tick)

        self._sess_timer = QTimer(self)
        self._sess_timer.setInterval(3000)
        self._sess_timer.timeout.connect(self._refresh_sessions_list)
        self._sess_timer.start()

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
        lv.setContentsMargins(14, 12, 14, 12)
        lv.setSpacing(8)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(5)
        self._method_btns = []
        for idx, title in enumerate(["Token", "Browser", "QR Code", "Email", "Import"]):
            b = QPushButton(title)
            b.setObjectName("SubTab")
            b.setFocusPolicy(Qt.NoFocus)
            b.setProperty("active", idx == 0)
            b.clicked.connect(lambda _c=False, i=idx: self._switch_login_method(i))
            self._method_btns.append(b)
            mode_row.addWidget(b)
        mode_row.addStretch()
        btn_opts = QPushButton("Options...")
        btn_opts.setObjectName("SubTab")
        btn_opts.setFocusPolicy(Qt.NoFocus)
        btn_opts.clicked.connect(self._open_launch_options)
        mode_row.addWidget(btn_opts)
        lv.addLayout(mode_row)

        self.login_stack = QStackedWidget()
        lv.addWidget(self.login_stack, 1)

        p_tok = QWidget()
        tl = QVBoxLayout(p_tok)
        tl.setContentsMargins(0, 2, 0, 0)
        tl.setSpacing(8)

        tok_hdr = QHBoxLayout()
        tok_hdr.addWidget(QLabel("Discord Token", objectName="FieldLabel"))
        tok_hdr.addStretch()
        self.lbl_uid_hint = QLabel("", objectName="HintLabel")
        tok_hdr.addWidget(self.lbl_uid_hint)
        tl.addLayout(tok_hdr)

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
        tl.addLayout(tok_row)

        cfg_row = QHBoxLayout()
        cfg_row.setSpacing(10)

        b_col = QVBoxLayout()
        b_col.setSpacing(3)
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
        p_col.setSpacing(3)
        p_col.addWidget(QLabel("Profile Mode", objectName="FieldLabel"))
        self.cb_profile = QComboBox()
        self.cb_profile.addItem("Multi-Session (isolated)", False)
        self.cb_profile.addItem("Account Profile (persistent)", True)
        if self.settings.get("persistent_profile", False):
            self.cb_profile.setCurrentIndex(1)
        p_col.addWidget(self.cb_profile)
        cfg_row.addLayout(p_col, 1)
        tl.addLayout(cfg_row)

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
        tl.addLayout(btn_row)
        self.login_stack.addWidget(p_tok)

        p_br = QWidget()
        bl = QVBoxLayout(p_br)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(9)
        bl.addWidget(QLabel("Interactive Browser Login (Auto-Capture)", objectName="FieldLabel"))
        lbl_br_info = QLabel(
            "Opens a clean isolated browser on discord.com/login. Log in normally (email, passkey, 2FA, or captcha) "
            "and CordSwitch grabs the token automatically and saves it to your vault.",
            objectName="HintLabel",
        )
        lbl_br_info.setWordWrap(True)
        bl.addWidget(lbl_br_info)

        self.chk_br_autolaunch = QCheckBox("Launch saved profile after capture")
        self.chk_br_autolaunch.setChecked(True)
        self.chk_br_autolaunch.setStyleSheet("color: #E6E8EC;")
        bl.addWidget(self.chk_br_autolaunch)

        br_row = QHBoxLayout()
        self.btn_br_start = QPushButton("Open Browser Login")
        self.btn_br_start.setObjectName("BtnBlurple")
        self.btn_br_start.setFocusPolicy(Qt.NoFocus)
        self.btn_br_start.clicked.connect(self._on_interactive_login)
        br_row.addWidget(self.btn_br_start)
        self.btn_br_cancel = QPushButton("Cancel")
        self.btn_br_cancel.setEnabled(False)
        self.btn_br_cancel.setFocusPolicy(Qt.NoFocus)
        self.btn_br_cancel.clicked.connect(self._on_interactive_cancel)
        br_row.addWidget(self.btn_br_cancel)
        br_row.addStretch()
        bl.addLayout(br_row)
        bl.addStretch()
        self.login_stack.addWidget(p_br)

        p_qr = QWidget()
        ql = QHBoxLayout(p_qr)
        ql.setContentsMargins(0, 4, 0, 0)
        ql.setSpacing(12)

        qr_box = QFrame()
        qr_box.setFixedSize(148, 148)
        qr_box.setStyleSheet("background-color: #FFFFFF; border-radius: 7px;")
        qb_lay = QVBoxLayout(qr_box)
        qb_lay.setContentsMargins(6, 6, 6, 6)
        self.lbl_qr_img = QLabel("Click\nGenerate QR")
        self.lbl_qr_img.setAlignment(Qt.AlignCenter)
        self.lbl_qr_img.setStyleSheet("color: #202328; font-weight: 600; font-size: 12px;")
        qb_lay.addWidget(self.lbl_qr_img)
        ql.addWidget(qr_box)

        qr_right = QVBoxLayout()
        qr_right.setSpacing(7)
        qr_right.addWidget(QLabel("QR Code Login (Discord Mobile)", objectName="FieldLabel"))
        lbl_qr_hint = QLabel(
            "Open Discord on your phone -> Settings -> Scan QR Code. CordSwitch receives the token as soon as you approve.",
            objectName="HintLabel",
        )
        lbl_qr_hint.setWordWrap(True)
        qr_right.addWidget(lbl_qr_hint)

        self.chk_qr_autolaunch = QCheckBox("Launch browser after QR approval")
        self.chk_qr_autolaunch.setChecked(True)
        self.chk_qr_autolaunch.setStyleSheet("color: #E6E8EC;")
        qr_right.addWidget(self.chk_qr_autolaunch)

        qr_btns = QHBoxLayout()
        self.btn_qr_start = QPushButton("Generate QR")
        self.btn_qr_start.setObjectName("BtnBlurple")
        self.btn_qr_start.setFocusPolicy(Qt.NoFocus)
        self.btn_qr_start.clicked.connect(self._on_qr_start)
        qr_btns.addWidget(self.btn_qr_start)
        self.btn_qr_stop = QPushButton("Stop")
        self.btn_qr_stop.setEnabled(False)
        self.btn_qr_stop.setFocusPolicy(Qt.NoFocus)
        self.btn_qr_stop.clicked.connect(self._stop_qr_session)
        qr_btns.addWidget(self.btn_qr_stop)
        qr_btns.addStretch()
        qr_right.addLayout(qr_btns)
        qr_right.addStretch()
        ql.addLayout(qr_right, 1)
        self.login_stack.addWidget(p_qr)

        p_cred = QWidget()
        cl = QVBoxLayout(p_cred)
        cl.setContentsMargins(0, 4, 0, 0)
        cl.setSpacing(7)
        cl.addWidget(QLabel("Email / Phone & Password", objectName="FieldLabel"))

        cred_row = QHBoxLayout()
        cred_row.setSpacing(6)
        self.ed_email = QLineEdit()
        self.ed_email.setPlaceholderText("Email or phone...")
        cred_row.addWidget(self.ed_email, 1)
        self.ed_cred_pw = QLineEdit()
        self.ed_cred_pw.setEchoMode(QLineEdit.Password)
        self.ed_cred_pw.setPlaceholderText("Password...")
        self.ed_cred_pw.returnPressed.connect(self._on_cred_login)
        cred_row.addWidget(self.ed_cred_pw, 1)
        cl.addLayout(cred_row)

        cred_act = QHBoxLayout()
        self.btn_cred_login = QPushButton("Sign In")
        self.btn_cred_login.setObjectName("BtnPrimary")
        self.btn_cred_login.setFocusPolicy(Qt.NoFocus)
        self.btn_cred_login.clicked.connect(self._on_cred_login)
        cred_act.addWidget(self.btn_cred_login)

        self.chk_cred_launch = QCheckBox("Launch after login")
        self.chk_cred_launch.setChecked(True)
        self.chk_cred_launch.setStyleSheet("color: #E6E8EC;")
        cred_act.addWidget(self.chk_cred_launch)

        self.btn_cred_browser = QPushButton("Use Browser Login")
        self.btn_cred_browser.setObjectName("BtnBlurple")
        self.btn_cred_browser.hide()
        self.btn_cred_browser.clicked.connect(self._jump_to_browser_login)
        cred_act.addWidget(self.btn_cred_browser)
        cred_act.addStretch()
        cl.addLayout(cred_act)

        self.mfa_panel = QWidget()
        ml = QHBoxLayout(self.mfa_panel)
        ml.setContentsMargins(0, 4, 0, 0)
        ml.setSpacing(6)
        self.ed_mfa = QLineEdit()
        self.ed_mfa.setPlaceholderText("2FA / Backup code...")
        self.ed_mfa.returnPressed.connect(self._on_mfa_totp)
        ml.addWidget(self.ed_mfa, 1)
        self.btn_mfa_ok = QPushButton("Verify 2FA")
        self.btn_mfa_ok.setObjectName("BtnBlurple")
        self.btn_mfa_ok.clicked.connect(self._on_mfa_totp)
        ml.addWidget(self.btn_mfa_ok)
        self.btn_sms_send = QPushButton("Send SMS")
        self.btn_sms_send.clicked.connect(self._on_mfa_sms_send)
        ml.addWidget(self.btn_sms_send)
        self.btn_sms_ok = QPushButton("Verify SMS")
        self.btn_sms_ok.hide()
        self.btn_sms_ok.clicked.connect(self._on_mfa_sms_submit)
        ml.addWidget(self.btn_sms_ok)
        self.mfa_panel.hide()
        cl.addWidget(self.mfa_panel)

        cl.addStretch()
        self.login_stack.addWidget(p_cred)

        p_imp = QWidget()
        il = QVBoxLayout(p_imp)
        il.setContentsMargins(0, 4, 0, 0)
        il.setSpacing(7)
        il.addWidget(QLabel("Batch Token Import & Encrypted Backup", objectName="FieldLabel"))
        self.ed_batch = QTextEdit()
        self.ed_batch.setPlaceholderText("Paste tokens here (one per line, email:pass:token supported)...")
        self.ed_batch.setFixedHeight(84)
        il.addWidget(self.ed_batch)

        imp_row = QHBoxLayout()
        imp_row.setSpacing(6)
        b_txt = QPushButton("Load .txt...")
        b_txt.clicked.connect(self._on_load_txt)
        imp_row.addWidget(b_txt)
        b_bak = QPushButton("Restore .cswitch...")
        b_bak.clicked.connect(self._on_import_backup)
        imp_row.addWidget(b_bak)
        imp_row.addStretch()
        self.btn_batch = QPushButton("Verify & Import All")
        self.btn_batch.setObjectName("BtnPrimary")
        self.btn_batch.clicked.connect(self._on_batch_import)
        imp_row.addWidget(self.btn_batch)
        il.addLayout(imp_row)
        il.addStretch()
        self.login_stack.addWidget(p_imp)

        status_box = QFrame(objectName="StatusBox")
        sb_lay = QHBoxLayout(status_box)
        sb_lay.setContentsMargins(12, 9, 12, 9)
        sb_lay.setSpacing(12)

        self.lbl_avatar = QLabel()
        self.lbl_avatar.setFixedSize(42, 42)
        self.lbl_avatar.setPixmap(make_circle_avatar("", "C", 42))
        sb_lay.addWidget(self.lbl_avatar)

        sb_text = QVBoxLayout()
        sb_text.setSpacing(2)
        self.lbl_status_title = QLabel("Ready.")
        self.lbl_status_title.setStyleSheet("font-weight: 700; font-size: 13px; color: #E6E8EC;")
        self.lbl_status_sub = QLabel("Enter a token, scan a QR code, or sign in via browser.")
        self.lbl_status_sub.setStyleSheet("font-size: 11.5px; color: #8E94A0;")
        self.lbl_status_sub.setWordWrap(True)
        sb_text.addWidget(self.lbl_status_title)
        sb_text.addWidget(self.lbl_status_sub)
        sb_lay.addLayout(sb_text, 1)

        lv.addWidget(status_box)
        self.stack.addWidget(t_login)

    def _switch_login_method(self, idx: int):
        self.login_stack.setCurrentIndex(idx)
        for i, b in enumerate(self._method_btns):
            b.setProperty("active", i == idx)
            b.style().unpolish(b)
            b.style().polish(b)
        if idx != 2 and self._qr_thread is not None and self._qr_thread.isRunning():
            self._stop_qr_session()

    def _open_launch_options(self):
        dlg = LaunchOptionsDialog(self.settings, self._runtime_proxy, self._runtime_url, self)
        if dlg.exec() == LaunchOptionsDialog.Accepted:
            self._runtime_proxy = dlg.ed_proxy.text().strip()
            self._runtime_url = dlg.ed_start_url.text().strip()
            self.settings["default_start_url"] = self._runtime_url
            self.settings["incognito"] = dlg.chk_incognito.isChecked()
            self.settings["auto_paste"] = dlg.chk_auto_paste.isChecked()
            self.settings["auto_clean_temp"] = dlg.chk_auto_clean.isChecked()
            vault.save_settings(self.settings)
            self._set_status("Options updated.", "#8EA1E1")

    def _build_accounts_tab(self):
        t_acc = QWidget()
        av = QVBoxLayout(t_acc)
        av.setContentsMargins(14, 14, 14, 14)
        av.setSpacing(8)

        av_top = QHBoxLayout()
        av_top.setSpacing(6)
        self.ed_acc_search = QLineEdit()
        self.ed_acc_search.setPlaceholderText("Search name, ID, @tag, note...")
        self.ed_acc_search.textChanged.connect(self._refresh_accounts_list)
        av_top.addWidget(self.ed_acc_search, 1)

        self.cb_acc_filter = QComboBox()
        self.cb_acc_filter.setFixedWidth(100)
        self.cb_acc_filter.addItem("All", "all")
        self.cb_acc_filter.addItem("Favorites", "fav")
        self.cb_acc_filter.addItem("Valid", "valid")
        self.cb_acc_filter.addItem("Issues", "bad")
        self.cb_acc_filter.currentIndexChanged.connect(self._refresh_accounts_list)
        av_top.addWidget(self.cb_acc_filter)

        self.btn_check_all = QPushButton("Verify All")
        self.btn_check_all.setFocusPolicy(Qt.NoFocus)
        self.btn_check_all.clicked.connect(self._on_check_all)
        av_top.addWidget(self.btn_check_all)

        btn_bak_menu = QPushButton("Backup")
        btn_bak_menu.setFocusPolicy(Qt.NoFocus)
        menu = QMenu(btn_bak_menu)
        menu.addAction("Export Encrypted Backup (.cswitch)", self._on_export_backup)
        menu.addAction("Import Backup (.cswitch)", self._on_import_backup)
        menu.addAction("Export Token List (.txt)", self._on_export_txt)
        btn_bak_menu.setMenu(menu)
        av_top.addWidget(btn_bak_menu)
        av.addLayout(av_top)

        self.lst_accounts = QListWidget()
        self.lst_accounts.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.lst_accounts.itemDoubleClicked.connect(lambda _: self._on_account_login())
        av.addWidget(self.lst_accounts, 1)

        av_btns = QHBoxLayout()
        av_btns.setSpacing(6)
        b_acc_login = QPushButton("Launch Selected")
        b_acc_login.setFocusPolicy(Qt.NoFocus)
        b_acc_login.setObjectName("BtnPrimary")
        b_acc_login.clicked.connect(self._on_account_login)

        b_acc_fav = QPushButton("★ Fav")
        b_acc_fav.setFocusPolicy(Qt.NoFocus)
        b_acc_fav.clicked.connect(self._on_account_fav)

        b_acc_edit = QPushButton("Edit")
        b_acc_edit.setFocusPolicy(Qt.NoFocus)
        b_acc_edit.clicked.connect(self._on_account_edit)

        b_acc_copy = QPushButton("Copy Token")
        b_acc_copy.setFocusPolicy(Qt.NoFocus)
        b_acc_copy.clicked.connect(self._on_account_copy)

        b_acc_del = QPushButton("Remove")
        b_acc_del.setFocusPolicy(Qt.NoFocus)
        b_acc_del.setObjectName("BtnDanger")
        b_acc_del.clicked.connect(self._on_account_delete)

        av_btns.addWidget(b_acc_login, 1)
        av_btns.addWidget(b_acc_fav)
        av_btns.addWidget(b_acc_edit)
        av_btns.addWidget(b_acc_copy)
        av_btns.addWidget(b_acc_del)
        av.addLayout(av_btns)
        self.stack.addWidget(t_acc)

    def _build_profile_tab(self):
        t_prof = QWidget()
        pv = QVBoxLayout(t_prof)
        pv.setContentsMargins(14, 14, 14, 14)
        pv.setSpacing(8)

        top_row = QHBoxLayout()
        self.lbl_prof_summary = QLabel("Uses the token currently entered in Login.", objectName="HintLabel")
        top_row.addWidget(self.lbl_prof_summary, 1)

        b_tpl = QPushButton("Templates")
        b_tpl.setFocusPolicy(Qt.NoFocus)
        tmenu = QMenu(b_tpl)
        tmenu.addAction("Apply Preset...", self._on_apply_template)
        tmenu.addAction("Save Current as Preset...", self._on_save_template)
        tmenu.addAction("Delete Preset...", self._on_delete_template)
        b_tpl.setMenu(tmenu)
        top_row.addWidget(b_tpl)

        self.btn_prof_inspect = QPushButton("Servers / Inspector")
        self.btn_prof_inspect.setFocusPolicy(Qt.NoFocus)
        self.btn_prof_inspect.clicked.connect(self._on_open_inspector)
        top_row.addWidget(self.btn_prof_inspect)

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
        self.lbl_avatar.setPixmap(make_circle_avatar(avatar_path, letter, 42))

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
            age = api.account_age_label(uid) if uid else ""
            self.lbl_uid_hint.setText(f"Format OK  •  ID: {uid} ({age})" if uid else "Format OK (MFA)")
        else:
            self.lbl_uid_hint.setStyleSheet("color: #FAA61A; font-size: 11.5px;")
            self.lbl_uid_hint.setText("Invalid format")

    def _save_verified_entry(self, token: str, info: dict) -> dict:
        uid = info.get("id") or api.decode_user_id(token) or uuid.uuid4().hex[:10]
        enc = vault.dpapi_protect(token)
        existing = next((a for a in self.accounts if a.get("id") == uid), None)
        entry = existing if existing else {"id": uid}
        entry["encrypted_token"] = enc
        entry["username"] = info.get("username") or entry.get("username") or f"user_{uid}"
        entry["global_name"] = info.get("global_name") or ""
        entry["avatar"] = info.get("avatar") or ""
        entry["mfa_enabled"] = bool(info.get("mfa_enabled"))
        entry["verified"] = bool(info.get("verified"))
        entry["premium_type"] = int(info.get("premium_type") or 0)
        entry["health"] = info.get("status") or "OK"
        entry["last_used"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        if not existing:
            self.accounts.insert(0, entry)
        vault.save_accounts(self.accounts)
        return entry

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
                age = api.account_age_label(res.get("id", ""))
                self._set_status(
                    f"{disp} (@{res['username']})",
                    "#3BA55D",
                    f"ID: {res['id']} ({age})  •  {mfa}  •  {ver}  •  {nitro}",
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
            entry = self._save_verified_entry(t, info)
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

    def _complete_acquired_token(self, token: str, launch_after: bool, source_label: str):
        self.ed_token.setText(token)
        self._set_status(f"{source_label} succeeded", "#E6E8EC", "Verifying & saving account...")

        def work():
            info = api.check_discord_token(token)
            if info.get("status") != "OK":
                return {"ok": False, "error": info.get("error", "Verification failed")}
            entry = self._save_verified_entry(token, info)
            return {"ok": True, "entry": entry, "info": info}

        def done(res):
            if not res.get("ok"):
                self._set_status(f"{source_label} check failed", "#ED4245", res.get("error", ""))
                return
            entry = res["entry"]
            info = res["info"]
            self.last_check = info
            self._refresh_accounts_list()
            disp = entry.get("global_name") or ("@" + entry.get("username", ""))
            self._set_status(
                f"Saved: {disp}",
                "#3BA55D",
                f"Captured via {source_label}. Stored with DPAPI encryption.",
                info.get("avatar_path", ""),
                disp,
            )
            if launch_after:
                self._launch(
                    token,
                    entry.get("id", ""),
                    disp,
                    proxy=entry.get("proxy", ""),
                    start_url=entry.get("start_url", ""),
                    incognito=bool(entry.get("incognito", False)),
                )

        self._run_async(work, done, lambda e: self._set_status("Error", "#ED4245", e))

    def _on_interactive_login(self):
        br = self.cb_browser.currentData()
        if not br:
            self._set_status("No browser detected", "#ED4245", "Install Chrome, Edge, Brave, or Opera.")
            return
        self._interactive_stop = threading.Event()
        self.btn_br_start.setEnabled(False)
        self.btn_br_cancel.setEnabled(True)
        self._set_status(f"Opening {br['name']}...", "#E6E8EC", "Sign in to Discord in the browser window.")
        proxy = self._runtime_proxy
        launch_after = self.chk_br_autolaunch.isChecked()

        def done(tok):
            self.btn_br_start.setEnabled(True)
            self.btn_br_cancel.setEnabled(False)
            self._complete_acquired_token(tok, launch_after, "Browser Login")

        def err(msg):
            self.btn_br_start.setEnabled(True)
            self.btn_br_cancel.setEnabled(False)
            self._set_status("Browser login stopped", "#FAA61A", msg)

        self._run_async(browser.capture_token_interactive, done, err, br, self._interactive_stop, proxy)

    def _on_interactive_cancel(self):
        if self._interactive_stop is not None:
            self._interactive_stop.set()

    def _jump_to_browser_login(self):
        self._switch_login_method(1)
        self._on_interactive_login()

    def _on_qr_start(self):
        self._stop_qr_session()
        self.btn_qr_start.setEnabled(False)
        self.btn_qr_stop.setEnabled(True)
        self.lbl_qr_img.setPixmap(QPixmap())
        self.lbl_qr_img.setText("Connecting...")
        self._set_status("Connecting to Discord QR auth...", "#E6E8EC", "Generating temporary RSA keypair.")

        th = remote_auth.RemoteAuthThread(self)
        th.qr_ready.connect(self._on_qr_ready)
        th.scanned.connect(self._on_qr_scanned)
        th.token_received.connect(self._on_qr_token)
        th.cancelled.connect(self._on_qr_cancelled)
        th.failed.connect(self._on_qr_failed)
        self._qr_thread = th
        th.start()

    def _stop_qr_session(self):
        self._qr_timer.stop()
        if self._qr_thread is not None:
            self._qr_thread.stop()
            self._qr_thread.wait(1200)
            self._qr_thread = None
        self.btn_qr_start.setEnabled(True)
        self.btn_qr_stop.setEnabled(False)

    def _on_qr_ready(self, png_bytes: bytes, _url: str, timeout_sec: int):
        pm = QPixmap()
        pm.loadFromData(png_bytes)
        self.lbl_qr_img.setPixmap(pm.scaled(136, 136, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self._qr_remaining = timeout_sec
        self._qr_timer.start()
        self._set_status("QR Code Ready", "#8EA1E1", f"Scan with the Discord mobile app ({timeout_sec}s left).")

    def _on_qr_tick(self):
        self._qr_remaining = max(0, self._qr_remaining - 1)
        if self._qr_remaining <= 0:
            self._stop_qr_session()
            self.lbl_qr_img.setPixmap(QPixmap())
            self.lbl_qr_img.setText("Expired")
            self._set_status("QR code expired", "#FAA61A", "Click Generate QR to try again.")
        else:
            self.lbl_status_sub.setText(f"Scan with the Discord mobile app ({self._qr_remaining}s left).")

    def _on_qr_scanned(self, user_info: dict):
        self._qr_timer.stop()
        uname = user_info.get("username") or user_info.get("id")
        self._set_status(f"Scanned by {uname}", "#8EA1E1", "Approve the login on your phone.")

    def _on_qr_token(self, token: str):
        self._stop_qr_session()
        self._complete_acquired_token(token, self.chk_qr_autolaunch.isChecked(), "QR Login")

    def _on_qr_cancelled(self, reason: str):
        self._stop_qr_session()
        self._set_status("QR cancelled", "#FAA61A", reason)

    def _on_qr_failed(self, msg: str):
        self._stop_qr_session()
        self._set_status("QR failed", "#ED4245", msg)

    def _on_cred_login(self):
        email = self.ed_email.text().strip()
        pw = self.ed_cred_pw.text()
        if not email or not pw:
            self._set_status("Missing credentials", "#FAA61A", "Enter email/phone and password.")
            return
        self.mfa_panel.hide()
        self.btn_cred_browser.hide()
        self.btn_cred_login.setEnabled(False)
        self._set_status("Signing in...", "#E6E8EC", "Contacting Discord auth.")

        def done(res):
            self.btn_cred_login.setEnabled(True)
            st = res.get("status")
            if st == "ok" and res.get("token"):
                self._complete_acquired_token(res["token"], self.chk_cred_launch.isChecked(), "Email Login")
            elif st == "mfa":
                self._mfa_ticket = res["ticket"]
                self.mfa_panel.show()
                self.ed_mfa.clear()
                self.ed_mfa.setFocus()
                self.btn_sms_send.setVisible(bool(res.get("sms")))
                self.btn_sms_ok.hide()
                self._set_status("2FA Required", "#8EA1E1", "Enter your authenticator, backup, or SMS code.")
            elif st == "captcha_required":
                self.btn_cred_browser.show()
                self._set_status("Captcha Required", "#FAA61A", res.get("error", "Use Browser Login instead."))
            else:
                self._set_status("Login Failed", "#ED4245", res.get("error", "Invalid credentials."))

        def err(msg):
            self.btn_cred_login.setEnabled(True)
            self._set_status("Login Error", "#ED4245", msg)

        self._run_async(api.login_with_credentials, done, err, email, pw)

    def _on_mfa_totp(self):
        code = self.ed_mfa.text().strip()
        if not self._mfa_ticket or not code:
            return
        self.btn_mfa_ok.setEnabled(False)

        def done(res):
            self.btn_mfa_ok.setEnabled(True)
            if res.get("status") == "ok" and res.get("token"):
                self.mfa_panel.hide()
                self._complete_acquired_token(res["token"], self.chk_cred_launch.isChecked(), "2FA Login")
            else:
                self._set_status("2FA Failed", "#ED4245", res.get("error", "Invalid code."))

        self._run_async(
            api.submit_mfa_totp,
            done,
            lambda e: (self.btn_mfa_ok.setEnabled(True), self._set_status("2FA Error", "#ED4245", e)),
            self._mfa_ticket,
            code,
        )

    def _on_mfa_sms_send(self):
        if not self._mfa_ticket:
            return
        self._run_async(
            api.send_mfa_sms,
            lambda r: (
                self.btn_sms_ok.show() if r.get("status") == "ok" else None,
                self._set_status(
                    "SMS Sent" if r.get("status") == "ok" else "SMS Failed",
                    "#8EA1E1" if r.get("status") == "ok" else "#ED4245",
                    f"Code sent to {r.get('phone', 'phone')}" if r.get("status") == "ok" else r.get("error", ""),
                ),
            ),
            lambda e: self._set_status("SMS Error", "#ED4245", e),
            self._mfa_ticket,
        )

    def _on_mfa_sms_submit(self):
        code = self.ed_mfa.text().strip()
        if not self._mfa_ticket or not code:
            return
        self._run_async(
            api.submit_mfa_sms,
            lambda res: (
                (self.mfa_panel.hide(), self._complete_acquired_token(res["token"], self.chk_cred_launch.isChecked(), "SMS 2FA"))
                if res.get("status") == "ok" and res.get("token")
                else self._set_status("SMS Code Invalid", "#ED4245", res.get("error", ""))
            ),
            lambda e: self._set_status("SMS Error", "#ED4245", e),
            self._mfa_ticket,
            code,
        )

    def _on_load_txt(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Token List", "", "Text Files (*.txt *.csv *.log);;All Files (*.*)")
        if path:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                self.ed_batch.setPlainText(f.read())

    def _on_batch_import(self):
        tokens = api.extract_tokens_from_text(self.ed_batch.toPlainText())
        if not tokens:
            self._set_status("Nothing to import", "#FAA61A", "No valid Discord tokens found in input.")
            return
        self.btn_batch.setEnabled(False)
        self._set_status(f"Verifying {len(tokens)} token(s)...", "#E6E8EC", "Please wait.")

        def work():
            ok_cnt = 0
            bad_cnt = 0
            for t in tokens:
                res = api.check_discord_token(t)
                if res.get("status") == "OK":
                    self._save_verified_entry(t, res)
                    ok_cnt += 1
                else:
                    bad_cnt += 1
            return ok_cnt, bad_cnt

        def done(res):
            ok_cnt, bad_cnt = res
            self.btn_batch.setEnabled(True)
            self._refresh_accounts_list()
            self._set_status(f"Imported {ok_cnt} account(s)", "#3BA55D" if ok_cnt else "#FAA61A", f"{bad_cnt} invalid or skipped.")

        def err(msg):
            self.btn_batch.setEnabled(True)
            self._set_status("Import Failed", "#ED4245", msg)

        self._run_async(work, done, err)

    def _on_export_backup(self):
        if not self.accounts:
            return
        dlg = BackupPasswordDialog("Export Encrypted Backup", "Set a password for this .cswitch backup file:", True, self)
        if dlg.exec() != BackupPasswordDialog.Accepted:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save Backup", "cordswitch-vault.cswitch", "CordSwitch Backup (*.cswitch)")
        if not path:
            return
        cnt = vault.export_vault_backup(path, dlg.password(), self.accounts)
        self._set_status("Backup Exported", "#3BA55D", f"Saved {cnt} account(s) encrypted.")

    def _on_import_backup(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Backup", "", "CordSwitch Backup (*.cswitch)")
        if not path:
            return
        dlg = BackupPasswordDialog("Decrypt Backup", "Enter the password used to encrypt this backup:", False, self)
        if dlg.exec() != BackupPasswordDialog.Accepted:
            return
        try:
            items = vault.import_vault_backup(path, dlg.password())
        except Exception as ex:
            self._set_status("Import Failed", "#ED4245", str(ex))
            return
        for it in items:
            uid = it.get("id")
            existing = next((a for a in self.accounts if a.get("id") == uid), None)
            if existing:
                self.accounts[self.accounts.index(existing)] = it
            else:
                self.accounts.insert(0, it)
        vault.save_accounts(self.accounts)
        self._refresh_accounts_list()
        self._set_status("Backup Restored", "#3BA55D", f"Loaded {len(items)} account(s).")

    def _on_export_txt(self):
        if not self.accounts:
            return
        if QMessageBox.warning(
            self,
            "Plaintext Export",
            "This exports raw Discord tokens in plaintext. Keep the file private.\n\nContinue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export Tokens", "tokens.txt", "Text Files (*.txt)")
        if path:
            cnt = vault.export_tokens_txt(path, self.accounts)
            self._set_status("Tokens Exported", "#8EA1E1", f"Wrote {cnt} token(s).")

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

    def _launch(self, token: str, uid: str, label: str, proxy: str = "", start_url: str = "", incognito: bool | None = None):
        br = self.cb_browser.currentData()
        if not br:
            self._set_status("No browser detected", "#ED4245", "Please install Chrome, Edge, Brave, or Opera.")
            return

        persistent = bool(self.cb_profile.currentData())
        self.settings["default_browser"] = br["name"]
        self.settings["persistent_profile"] = persistent
        vault.save_settings(self.settings)

        eff_proxy = proxy if proxy else self._runtime_proxy
        eff_url = start_url if start_url else self._runtime_url
        eff_incog = bool(self.settings.get("incognito", False)) if incognito is None else incognito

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

        self._run_async(browser.launch_browser_with_token, done, err, br, token, persistent, uid, label, eff_proxy, eff_url, eff_incog)

    def _refresh_accounts_list(self):
        self.lst_accounts.clear()
        self.tab_bar.setTabText(1, f"Accounts ({len(self.accounts)})")
        q = self.ed_acc_search.text().strip().lower() if hasattr(self, "ed_acc_search") else ""
        flt = self.cb_acc_filter.currentData() if hasattr(self, "cb_acc_filter") else "all"

        filtered = []
        for acc in self.accounts:
            h = acc.get("health", "OK")
            if flt == "fav" and not acc.get("favorite"):
                continue
            if flt == "valid" and h != "OK":
                continue
            if flt == "bad" and h == "OK":
                continue
            if q:
                hay = " ".join([
                    str(acc.get("id", "")),
                    str(acc.get("username", "")),
                    str(acc.get("global_name", "")),
                    str(acc.get("note", "")),
                    " ".join(acc.get("tags") or []),
                ]).lower()
                if q not in hay:
                    continue
            filtered.append(acc)

        filtered.sort(key=lambda a: (not bool(a.get("favorite")), (a.get("global_name") or a.get("username") or "").lower()))

        for acc in filtered:
            fav = "★ " if acc.get("favorite") else ""
            disp = acc.get("global_name") or acc.get("username") or "Discord Account"
            mfa = " [2FA]" if acc.get("mfa_enabled") else ""
            nitro = f" • {api.nitro_label(acc.get('premium_type', 0))}" if acc.get("premium_type", 0) > 0 else ""
            health = acc.get("health", "")
            h_txt = f" [{health}]" if health and health != "OK" else ""
            tags = f"  [{', '.join(acc['tags'][:2])}]" if acc.get("tags") else ""
            note = f"  — {acc['note'][:20]}" if acc.get("note") else ""
            txt = f"{fav}{disp} (@{acc.get('username', '')}) • {acc.get('id', '')}{mfa}{nitro}{h_txt}{tags}{note}"
            item = QListWidgetItem(txt)
            av_path = api.get_avatar_path(acc.get("id", ""), acc.get("avatar", "")) if acc.get("avatar") else ""
            item.setIcon(QIcon(make_circle_avatar(av_path, disp, 32)))
            item.setData(Qt.UserRole, acc.get("id"))
            self.lst_accounts.addItem(item)

    def _selected_accounts(self) -> list:
        items = self.lst_accounts.selectedItems()
        uids = [it.data(Qt.UserRole) for it in items]
        return [a for a in self.accounts if a.get("id") in uids]

    def _selected_account(self):
        accs = self._selected_accounts()
        return accs[0] if accs else None

    def _on_account_login(self):
        accs = self._selected_accounts()
        if not accs:
            return
        self.tab_bar.setCurrentIndex(0)
        for idx, acc in enumerate(accs):
            try:
                tok = vault.dpapi_unprotect(acc["encrypted_token"])
            except Exception as ex:
                self._set_status("Decryption failed", "#ED4245", str(ex))
                continue
            if idx == 0:
                self.ed_token.setText(tok)
            lbl = acc.get("global_name") or ("@" + acc.get("username", ""))
            QTimer.singleShot(
                idx * 450,
                lambda t=tok, u=acc.get("id", ""), l=lbl, a=acc: self._launch(
                    t, u, l, proxy=a.get("proxy", ""), start_url=a.get("start_url", ""), incognito=a.get("incognito")
                ),
            )

    def _on_account_fav(self):
        accs = self._selected_accounts()
        if not accs:
            return
        for acc in accs:
            acc["favorite"] = not bool(acc.get("favorite", False))
        vault.save_accounts(self.accounts)
        self._refresh_accounts_list()

    def _on_account_edit(self):
        acc = self._selected_account()
        if not acc:
            return
        dlg = AccountOptionsDialog(acc, self)
        if dlg.exec() == AccountOptionsDialog.Accepted:
            acc.update(dlg.values())
            vault.save_accounts(self.accounts)
            self._refresh_accounts_list()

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
        accs = self._selected_accounts()
        if not accs:
            return
        uids = {a.get("id") for a in accs}
        self.accounts = [a for a in self.accounts if a.get("id") not in uids]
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
                    a["health"] = res.get("status", "ERR")
                    if res.get("status") == "OK":
                        a["username"] = res["username"]
                        a["global_name"] = res["global_name"]
                        a["avatar"] = res["avatar"]
                        a["mfa_enabled"] = res["mfa_enabled"]
                        a["verified"] = res["verified"]
                        a["premium_type"] = res["premium_type"]
                        ok_cnt += 1
                except Exception:
                    a["health"] = "ERR"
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

    def _on_open_inspector(self):
        t = self._require_token_for_profile()
        if not t:
            return
        self.btn_prof_inspect.setEnabled(False)
        self._set_prof_msg("Loading inspector & server list...", "#E6E8EC")

        def work():
            summary = api.fetch_account_summary(t)
            if not summary.get("ok"):
                return summary
            guilds_res = api.fetch_user_guilds(t)
            nitro = api.fetch_nitro_details(t)
            return {
                "ok": True,
                "info": summary["info"],
                "guilds": guilds_res.get("guilds", []),
                "nitro": nitro,
            }

        def done(res):
            self.btn_prof_inspect.setEnabled(True)
            if not res.get("ok"):
                self._set_prof_msg(res.get("error", "Failed"), "#ED4245")
                return
            self._set_prof_msg(f"Loaded {len(res['guilds'])} server(s).", "#3BA55D")
            dlg = InspectorDialog(t, res["info"], res["nitro"], res["guilds"], self._run_async, self)
            dlg.exec()

        self._run_async(
            work,
            done,
            lambda e: (self.btn_prof_inspect.setEnabled(True), self._set_prof_msg(e, "#ED4245")),
        )

    def _on_apply_template(self):
        tpls = self.settings.get("bio_templates") or []
        if not tpls:
            self._set_prof_msg("No templates saved yet.", "#FAA61A")
            return
        names = [t.get("name", "Preset") for t in tpls]
        choice, ok = QInputDialog.getItem(self, "Apply Template", "Select preset:", names, 0, False)
        if not ok or not choice:
            return
        tpl = next((t for t in tpls if t.get("name") == choice), None)
        if not tpl:
            return
        self.ed_bio.setText(tpl.get("bio", ""))
        self.ed_pronouns.setText(tpl.get("pronouns", ""))
        idx = self.cb_presence.findData(tpl.get("status", "online"))
        if idx >= 0:
            self.cb_presence.setCurrentIndex(idx)
        self.ed_custom_status.setText(tpl.get("custom_status", ""))
        self._set_prof_msg(f"Preset '{choice}' loaded into fields.", "#8EA1E1")

    def _on_save_template(self):
        name, ok = QInputDialog.getText(self, "Save Template", "Preset name:")
        if not ok or not name.strip():
            return
        tpl = {
            "name": name.strip(),
            "bio": self.ed_bio.text().strip(),
            "pronouns": self.ed_pronouns.text().strip(),
            "status": self.cb_presence.currentData(),
            "custom_status": self.ed_custom_status.text().strip(),
        }
        tpls = [t for t in (self.settings.get("bio_templates") or []) if t.get("name") != tpl["name"]]
        tpls.append(tpl)
        self.settings["bio_templates"] = tpls
        vault.save_settings(self.settings)
        self._set_prof_msg(f"Preset '{tpl['name']}' saved.", "#3BA55D")

    def _on_delete_template(self):
        tpls = self.settings.get("bio_templates") or []
        if not tpls:
            return
        names = [t.get("name", "") for t in tpls]
        choice, ok = QInputDialog.getItem(self, "Delete Template", "Select preset:", names, 0, False)
        if not ok or not choice:
            return
        self.settings["bio_templates"] = [t for t in tpls if t.get("name") != choice]
        vault.save_settings(self.settings)
        self._set_prof_msg(f"Preset '{choice}' deleted.", "#8EA1E1")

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
        if self.settings.get("auto_clean_temp", True) and self.sessions:
            browser.clean_temp_sessions(self.sessions)
        sel = self.lst_sessions.currentRow()
        self.lst_sessions.clear()
        alive_cnt = 0
        for s in self.sessions:
            alive = browser.is_pid_alive(s["pid"])
            if alive:
                alive_cnt += 1
            st = "Active" if alive else "Exited"
            mode = "Multi-Session" if s["is_temp"] else "Account Profile"
            px = f", Proxy {s['proxy']}" if s.get("proxy") else ""
            it = QListWidgetItem(f"[{st}]  {s['label']}  ({s['browser']}, PID {s['pid']}, {s['started_at']}, {mode}{px})")
            it.setData(Qt.UserRole, s["pid"])
            self.lst_sessions.addItem(it)
        if 0 <= sel < self.lst_sessions.count():
            self.lst_sessions.setCurrentRow(sel)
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

    def closeEvent(self, event):
        self._stop_qr_session()
        if self._interactive_stop is not None:
            self._interactive_stop.set()
        super().closeEvent(event)
