"""Add/edit dialogs for servers and apps, plus small helper dialogs."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QSpinBox, QListWidget, QListWidgetItem, QRadioButton, QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
                               QComboBox, QPushButton, QCheckBox, QFrame, QButtonGroup,
                               QFileDialog, QMessageBox, QScrollArea, QWidget, QApplication, QSizePolicy)

from vault import ENVIRONMENTS, APP_TYPES, APP_TYPE_INFO, generate_password
from widgets import copy_value, mono_font, MASK, BulletListEditor


def label(text, hint=None):
    w = QLabel(text)
    w.setObjectName("FormLabel")
    if hint:
        w.setText(f"{text}  <span style='font-weight:400;color:#475569;font-size:12px'>{hint}</span>")
    return w


def field(lbl, widget, hint=None):
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(5)
    lay.addWidget(label(lbl, hint))
    if isinstance(widget, QWidget):
        lay.addWidget(widget)
    else:
        lay.addLayout(widget)
    return box


class PasswordInput(QWidget):
    def __init__(self, value="", generate=True):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.edit = QLineEdit(value)
        self.edit.setEchoMode(QLineEdit.Password)
        self.show_box = QCheckBox("Show")
        self.show_box.toggled.connect(
            lambda on: self.edit.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.show_box)
        if generate:
            g = QPushButton("Generate")
            g.setObjectName("Secondary")
            g.clicked.connect(lambda: (self.edit.setText(generate_password()), self.show_box.setChecked(True)))
            lay.addWidget(g)

    def text(self):
        return self.edit.text()

    def setText(self, t):
        self.edit.setText(t)


class BaseDialog(QDialog):
    def __init__(self, parent, title, subtitle=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        head = QFrame()
        head.setStyleSheet("border-bottom: 1px solid #E2E8F0;")
        hl = QVBoxLayout(head)
        hl.setContentsMargins(24, 18, 24, 14)
        t = QLabel(title)
        t.setStyleSheet("font-size: 20px; font-weight: 700; border: 0;")
        hl.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setTextFormat(Qt.RichText)
            s.setStyleSheet("color: #475569; border: 0;")
            hl.addWidget(s)
        outer.addWidget(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        # never squeeze the form: if it gets taller than the window, the window scrolls instead
        body.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.body = QVBoxLayout(body)
        self.body.setSizeConstraint(QVBoxLayout.SetMinimumSize)
        self.body.setContentsMargins(24, 18, 24, 18)
        self.body.setSpacing(14)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        foot = QFrame()
        foot.setStyleSheet("border-top: 1px solid #E2E8F0;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(24, 12, 24, 12)
        fl.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("Secondary")
        cancel.clicked.connect(self.reject)
        self.ok_btn = QPushButton("Save")
        self.ok_btn.setObjectName("Primary")
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self.on_ok)
        fl.addWidget(cancel)
        fl.addWidget(self.ok_btn)
        outer.addWidget(foot)
        self.result_data = None

    def on_ok(self):
        pass

    def warn(self, text):
        QMessageBox.warning(self, "HARPO", text)


def env_combo(value):
    c = QComboBox()
    c.setEditable(True)
    c.addItems(ENVIRONMENTS)
    c.setCurrentText(value or "Live")
    return c


def project_combo(projects, value):
    c = QComboBox()
    c.setEditable(True)
    c.addItems(projects)
    c.setCurrentText(value or (projects[0] if projects else ""))
    c.lineEdit().setPlaceholderText("e.g. Aurora")
    return c


class ServerDialog(BaseDialog):
    def __init__(self, parent, entry, projects, title="Add server"):
        super().__init__(parent, title)
        self.resize(640, 760)
        e = entry
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        self.project = project_combo(projects, e.get("project"))
        self.env = env_combo(e.get("env"))
        self.name = QLineEdit(e.get("name", ""))
        self.name.setPlaceholderText("e.g. ALC-APP-01")
        self.private_ip = QLineEdit(e.get("private_ip", ""))
        self.public_ip = QLineEdit(e.get("public_ip", ""))
        self.ssh_port = QLineEdit(e.get("ssh_port", "22") or "22")
        self.username = QLineEdit(e.get("username", ""))
        for w in (self.private_ip, self.public_ip, self.ssh_port):
            w.setFont(mono_font())
        self.password = PasswordInput(e.get("password", ""))
        grid.addWidget(field("Project", self.project), 0, 0)
        grid.addWidget(field("Environment", self.env), 0, 1)
        grid.addWidget(field("Server name", self.name), 1, 0, 1, 2)
        grid.addWidget(field("Private IP", self.private_ip), 2, 0)
        grid.addWidget(field("Public IP", self.public_ip), 2, 1)
        grid.addWidget(field("Username", self.username), 3, 0)
        grid.addWidget(field("SSH port", self.ssh_port), 3, 1)
        grid.addWidget(field("Password", self.password), 4, 0, 1, 2)
        self.body.addLayout(grid)
        self.modules = BulletListEditor(e.get("modules"), "Module name, e.g. Holdings", "Add module")
        self.body.addWidget(field("Modules running", self.modules))
        self.notes = BulletListEditor(e.get("notes"), "e.g. Holdings: Scheduler must NOT be enabled here", "Add note")
        self.body.addWidget(field("Notes", self.notes))
        self.body.addStretch(1)
        (self.name if not e.get("name") else self.password.edit).setFocus()

    def on_ok(self):
        d = {"kind": "server", "project": self.project.currentText().strip(), "env": self.env.currentText(),
             "name": self.name.text(), "private_ip": self.private_ip.text(), "public_ip": self.public_ip.text(),
             "ssh_port": self.ssh_port.text(), "username": self.username.text(),
             "password": self.password.text(), "modules": self.modules.values(),
             "notes": self.notes.values()}
        if not d["project"]:
            return self.warn("Please enter a project name.")
        if not (d["name"].strip() or d["private_ip"].strip() or d["public_ip"].strip()):
            return self.warn("Please enter a server name or an IP address.")
        self.result_data = d
        self.accept()


class AppDialog(BaseDialog):
    def __init__(self, parent, entry, projects, all_servers, title="Add app"):
        super().__init__(parent, title)
        self.resize(700, 860)
        e = entry
        self.all_servers = all_servers
        self._last_default_port = APP_TYPE_INFO.get(e.get("app_type", "Other"), ("", ""))[0]

        top = QGridLayout()
        top.setHorizontalSpacing(12)
        self.project = project_combo(projects, e.get("project"))
        self.env = env_combo(e.get("env"))
        top.addWidget(field("Project", self.project), 0, 0)
        top.addWidget(field("Environment", self.env), 0, 1)
        self.body.addLayout(top)

        caps = QLabel("APP TYPE")
        caps.setObjectName("SmallCaps")
        self.body.addWidget(caps)
        tiles = QGridLayout()
        tiles.setSpacing(8)
        self.type_group = QButtonGroup(self)
        for i, t in enumerate(APP_TYPES):
            b = QPushButton(t)
            b.setObjectName("TypeTile")
            b.setCheckable(True)
            b.setChecked(t == e.get("app_type", "Other"))
            self.type_group.addButton(b)
            tiles.addWidget(b, i // 4, i % 4)
        self.type_group.buttonClicked.connect(self.on_type)
        self.body.addLayout(tiles)

        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(12)
        self.name = QLineEdit(e.get("name", ""))
        self.server = QComboBox()
        self.server.addItem("— not linked —", "")
        for s in all_servers:
            self.server.addItem(f"{s['project']} › {s['env']} › {s['name']}  ({s['private_ip'] or s['public_ip']})", s["id"])
        idx = self.server.findData(e.get("server_id", ""))
        self.server.setCurrentIndex(max(idx, 0))
        self.host = QLineEdit(e.get("host", ""))
        self.host.setPlaceholderText("IP, hostname or https://… URL")
        self.port = QLineEdit(e.get("port", ""))
        self.username = QLineEdit(e.get("username", ""))
        self.password = PasswordInput(e.get("password", ""))
        self.database = QLineEdit(e.get("database", ""))
        self.database.setPlaceholderText("optional, e.g. analytics")
        for w in (self.host, self.port):
            w.setFont(mono_font())
        g.addWidget(field("Name", self.name), 0, 0)
        g.addWidget(field("Runs on server", self.server), 0, 1)
        g.addWidget(field("Host / URL", self.host), 1, 0)
        g.addWidget(field("Port", self.port), 1, 1)
        g.addWidget(field("Username", self.username), 2, 0)
        g.addWidget(field("Database / realm", self.database), 2, 1)
        g.addWidget(field("Password", self.password), 3, 0, 1, 2)
        self.body.addLayout(g)

        caps2 = QLabel("DOES IT NEED SSH DETAILS?")
        caps2.setObjectName("SmallCaps")
        self.body.addWidget(caps2)
        seg = QFrame()
        seg.setObjectName("SegmentSsh")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.direct_btn = QPushButton("Direct")
        self.ssh_btn = QPushButton("Needs SSH")
        grp = QButtonGroup(self)
        for b in (self.direct_btn, self.ssh_btn):
            b.setCheckable(True)
            grp.addButton(b)
            sl.addWidget(b)
        self.ssh_btn.setChecked(bool(e.get("ssh_enabled")))
        self.direct_btn.setChecked(not e.get("ssh_enabled"))
        row = QHBoxLayout()
        row.addWidget(seg)
        row.addStretch(1)
        self.body.addLayout(row)

        self.ssh_box = QFrame()
        self.ssh_box.setObjectName("SshBox")
        sg = QGridLayout(self.ssh_box)
        sg.setContentsMargins(16, 14, 16, 16)
        sg.setHorizontalSpacing(12)
        sg.setVerticalSpacing(10)
        self.fill_from = QComboBox()
        self.fill_from.addItem("— choose a saved server to copy its SSH details —", "")
        for s in all_servers:
            self.fill_from.addItem(f"{s['project']} › {s['env']} › {s['name']}  ({s['public_ip'] or s['private_ip']})", s["id"])
        self.fill_from.activated.connect(self.on_fill)
        self.ssh_host = QLineEdit(e.get("ssh_host", ""))
        self.ssh_port = QLineEdit(e.get("ssh_port", "22") or "22")
        self.ssh_user = QLineEdit(e.get("ssh_username", ""))
        self.ssh_password = PasswordInput(e.get("ssh_password", ""), generate=False)
        self.ssh_key = QLineEdit(e.get("ssh_key_path", ""))
        self.ssh_key.setPlaceholderText("optional, e.g. C:\\Keys\\aurora-live.pem")
        for w in (self.ssh_host, self.ssh_port, self.ssh_key):
            w.setFont(mono_font())
        browse = QPushButton("Browse")
        browse.setObjectName("Secondary")
        browse.clicked.connect(self.on_browse)
        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        key_row.addWidget(self.ssh_key, 1)
        key_row.addWidget(browse)
        sg.addWidget(field("Fill from saved server", self.fill_from, "optional"), 0, 0, 1, 2)
        sg.addWidget(field("SSH hostname / IP", self.ssh_host), 1, 0)
        sg.addWidget(field("SSH port", self.ssh_port), 1, 1)
        sg.addWidget(field("SSH username", self.ssh_user), 2, 0)
        sg.addWidget(field("SSH password", self.ssh_password), 2, 1)
        sg.addWidget(field("Key file", key_row, "optional, .pem / .ppk"), 3, 0, 1, 2)
        self.body.addWidget(self.ssh_box)
        self.ssh_btn.toggled.connect(self.ssh_box.setVisible)
        self.ssh_box.setVisible(self.ssh_btn.isChecked())

        self.notes = BulletListEditor(e.get("notes"), "e.g. Admin console only reachable from the bastion", "Add note")
        self.body.addWidget(field("Notes", self.notes))
        self.body.addStretch(1)
        self.name.setFocus()

    def current_type(self):
        b = self.type_group.checkedButton()
        return b.text() if b else "Other"

    def on_type(self, btn):
        t = btn.text()
        default = APP_TYPE_INFO.get(t, ("", ""))[0]
        if not self.port.text().strip() or self.port.text().strip() == self._last_default_port:
            self.port.setText(default)
        self._last_default_port = default
        if not self.name.text().strip() or self.name.text().strip() in APP_TYPES:
            self.name.setText(t if t != "Other" else "")

    def on_fill(self, idx):
        sid = self.fill_from.itemData(idx)
        s = next((x for x in self.all_servers if x["id"] == sid), None)
        if s:
            self.ssh_host.setText(s["public_ip"] or s["private_ip"])
            self.ssh_port.setText(s.get("ssh_port") or "22")
            self.ssh_user.setText(s["username"])
            self.ssh_password.setText(s["password"])

    def on_browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose SSH key file", "", "Key files (*.pem *.ppk *.key);;All files (*)")
        if path:
            self.ssh_key.setText(path)

    def on_ok(self):
        d = {"kind": "app", "project": self.project.currentText().strip(), "env": self.env.currentText(),
             "app_type": self.current_type(), "name": self.name.text().strip() or self.current_type(),
             "server_id": self.server.currentData() or "", "host": self.host.text(), "port": self.port.text(),
             "username": self.username.text(), "password": self.password.text(),
             "database": self.database.text(), "ssh_enabled": self.ssh_btn.isChecked(),
             "ssh_host": self.ssh_host.text(), "ssh_port": self.ssh_port.text(),
             "ssh_username": self.ssh_user.text(), "ssh_password": self.ssh_password.text(),
             "ssh_key_path": self.ssh_key.text(), "notes": self.notes.values()}
        if not d["project"]:
            return self.warn("Please enter a project name.")
        if d["ssh_enabled"] and not d["ssh_host"].strip():
            return self.warn("'Needs SSH' is selected: please enter the SSH hostname / IP.")
        self.result_data = d
        self.accept()


class HistoryDialog(QDialog):
    def __init__(self, parent, entry):
        super().__init__(parent)
        self.setWindowTitle(f"Password history – {entry['name']}")
        self.resize(420, 300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        hist = entry.get("history", [])
        if not hist:
            lay.addWidget(QLabel("No previous passwords saved yet."))
        else:
            lay.addWidget(QLabel("Click a row to copy that old password:"))
            for h in hist:
                b = QPushButton(f"{MASK}      used until {h.get('until', '')}")
                b.setObjectName("Tile")
                b.clicked.connect(lambda _=False, p=h["password"]: copy_value(p, "old password"))
                lay.addWidget(b)
        lay.addStretch(1)
        close = QPushButton("Close")
        close.setObjectName("Secondary")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignRight)


class ChangeMasterDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Change master password")
        self.resize(420, 220)
        self.value = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        self.p1 = QLineEdit()
        self.p2 = QLineEdit()
        for p in (self.p1, self.p2):
            p.setEchoMode(QLineEdit.Password)
        lay.addWidget(field("New master password", self.p1, "at least 8 characters"))
        lay.addWidget(field("Confirm", self.p2))
        ok = QPushButton("Change password")
        ok.setObjectName("Primary")
        ok.clicked.connect(self.on_ok)
        lay.addWidget(ok, 0, Qt.AlignRight)

    def on_ok(self):
        if len(self.p1.text()) < 8:
            return QMessageBox.warning(self, "HARPO", "Use at least 8 characters.")
        if self.p1.text() != self.p2.text():
            return QMessageBox.warning(self, "HARPO", "The passwords do not match.")
        self.value = self.p1.text()
        self.accept()


class AutoLockDialog(QDialog):
    """Lets the user choose how long HARPO stays unlocked without use (max 16 hours)."""
    PRESETS = [(15, "15 min"), (30, "30 min"), (60, "1 hour"), (120, "2 hours"), (240, "4 hours"),
               (480, "8 hours"), (720, "12 hours"), (960, "16 hours")]

    def __init__(self, parent, minutes, min_minutes, max_minutes):
        super().__init__(parent)
        self.setWindowTitle("Auto-lock time")
        self.resize(460, 300)
        self.minutes = None
        self.min_minutes, self.max_minutes = min_minutes, max_minutes
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        t = QLabel("Lock HARPO after it has not been used for:")
        t.setObjectName("FormLabel")
        lay.addWidget(t)

        grid = QGridLayout()
        grid.setSpacing(8)
        self.preset_group = QButtonGroup(self)
        for i, (m, text) in enumerate(self.PRESETS):
            b = QPushButton(text)
            b.setObjectName("TypeTile")
            b.setCheckable(True)
            b.setChecked(m == minutes)
            b.clicked.connect(lambda _=False, mm=m: self._set(mm))
            self.preset_group.addButton(b)
            grid.addWidget(b, i // 4, i % 4)
        lay.addLayout(grid)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("Or exactly:"))
        self.hours = QSpinBox()
        self.hours.setRange(0, max_minutes // 60)
        self.hours.setSuffix(" h")
        self.mins = QSpinBox()
        self.mins.setRange(0, 55)
        self.mins.setSingleStep(5)
        self.mins.setSuffix(" min")
        self.hours.setMinimumWidth(80)
        self.mins.setMinimumWidth(100)
        row.addWidget(self.hours)
        row.addWidget(self.mins)
        row.addStretch(1)
        lay.addLayout(row)
        self.hours.setValue(minutes // 60)
        self.mins.setValue(minutes % 60)
        self.hours.valueChanged.connect(self._spin_changed)
        self.mins.valueChanged.connect(self._spin_changed)

        self.hint = QLabel("")
        self.hint.setObjectName("Hint")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self._spin_changed()

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("Secondary")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Save")
        ok.setObjectName("Primary")
        ok.clicked.connect(self.on_ok)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)

    def _set(self, m):
        self.hours.blockSignals(True)
        self.mins.blockSignals(True)
        self.hours.setValue(m // 60)
        self.mins.setValue(m % 60)
        self.hours.blockSignals(False)
        self.mins.blockSignals(False)
        self._spin_changed()

    def _total(self):
        return self.hours.value() * 60 + self.mins.value()

    def _spin_changed(self):
        total = self._total()
        if self.hours.value() == self.max_minutes // 60 and self.mins.value():
            self.mins.setValue(0)          # 16 h is the maximum
            return
        for b in self.preset_group.buttons():
            b.setChecked(False)
        for b, (m, _) in zip(self.preset_group.buttons(), self.PRESETS):
            if m == total:
                b.setChecked(True)
        msg = "Maximum is 16 hours. "
        if total >= 8 * 60:
            msg += "Long times are convenient but riskier: always press Win+L (Mac: Ctrl+Cmd+Q) when you leave your desk."
        else:
            msg += "The timer restarts whenever you use the app."
        if total < self.min_minutes:
            msg = f"The shortest allowed time is {self.min_minutes} minutes."
        self.hint.setText(msg)

    def on_ok(self):
        total = self._total()
        if total < self.min_minutes:
            return QMessageBox.warning(self, "HARPO", f"Please choose at least {self.min_minutes} minutes.")
        self.minutes = min(total, self.max_minutes)
        self.accept()



def project_list(counts, checked=None):
    """Checkable list of projects. counts: {project: (servers, apps)}"""
    lst = QListWidget()
    lst.setMinimumHeight(150)
    for p in sorted(counts, key=str.lower):
        sv, ap = counts[p]
        it = QListWidgetItem(f"{p}      ({sv} servers, {ap} apps)")
        it.setData(Qt.UserRole, p)
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Checked if (checked is None or p in checked) else Qt.Unchecked)
        lst.addItem(it)
    return lst


def checked_projects(lst):
    return [lst.item(i).data(Qt.UserRole) for i in range(lst.count()) if lst.item(i).checkState() == Qt.Checked]


def select_buttons(lst):
    row = QHBoxLayout()
    for text, state in (("Select all", Qt.Checked), ("Select none", Qt.Unchecked)):
        b = QPushButton(text)
        b.setObjectName("Link")
        b.clicked.connect(lambda _=False, st=state: [lst.item(i).setCheckState(st) for i in range(lst.count())])
        row.addWidget(b)
    row.addStretch(1)
    return row


class TransferExportDialog(BaseDialog):
    """Send projects to a colleague. The receiver's one-time code decides who can open the file."""

    def __init__(self, parent, counts, preselect, verify_password):
        super().__init__(parent, "Send projects to another HARPO",
                         "Ask the receiver to click <b>File → Receive from another HARPO</b> and send you their code.")
        self.resize(640, 800)
        self.verify_password = verify_password
        self.ok_btn.setText("Create transfer file…")
        self.body.addWidget(label("Projects to send"))
        self.list = project_list(counts, preselect)
        self.body.addWidget(self.list)
        self.body.addLayout(select_buttons(self.list))

        self.body.addWidget(label("Environments"))
        envrow = QHBoxLayout()
        self.env_live = QCheckBox("Live")
        self.env_uat = QCheckBox("UAT")
        for c in (self.env_live, self.env_uat):
            c.setChecked(True)
            envrow.addWidget(c)
        envrow.addStretch(1)
        self.body.addLayout(envrow)

        code_row = QHBoxLayout()
        code_row.setSpacing(6)
        self.code = QLineEdit()
        self.code.setPlaceholderText("KL-XXXXX-XXXXX-…   (paste the receiver's code)")
        self.code.setFont(mono_font(10))
        paste = QPushButton("Paste")
        paste.setObjectName("Secondary")
        paste.clicked.connect(lambda: self.code.setText(QApplication.clipboard().text().strip()))
        code_row.addWidget(self.code, 1)
        code_row.addWidget(paste)
        self.body.addWidget(field("Receiver's code", code_row, "only their laptop will be able to open the file"))
        self.words = QLabel("")
        self.words.setWordWrap(True)
        self.words.setTextFormat(Qt.RichText)
        self.body.addWidget(self.words)
        self.code.textChanged.connect(self._code_changed)
        self._code_changed()

        self.pwd = QLineEdit()
        self.pwd.setEchoMode(QLineEdit.Password)
        self.pwd.setPlaceholderText("Your master password")
        self.body.addWidget(field("Confirm it's you", self.pwd, "your own master password"))
        self.body.addStretch(1)

    def _code_changed(self):
        from transfer import public_key_from_code, check_words, TransferError
        text = self.code.text().strip()
        if not text:
            self.words.setText("<span style='color:#475569'>The check words appear here once the code is pasted.</span>")
            return
        try:
            words = check_words(public_key_from_code(text))
        except TransferError as ex:
            self.words.setText(f"<span style='color:#B91C1C'>{ex}</span>")
            return
        self.words.setText("Check words: <b style='font-size:15px; color:#1E3A8A'>" + words + "</b><br>"
                           "<span style='color:#475569'>Ask the receiver to read their words: they must be exactly the same.</span>")

    def on_ok(self):
        from transfer import public_key_from_code, TransferError
        projects = checked_projects(self.list)
        envs = [e for e, c in (("Live", self.env_live), ("UAT", self.env_uat)) if c.isChecked()]
        if not projects:
            return self.warn("Tick at least one project.")
        if not envs:
            return self.warn("Tick Live, UAT or both.")
        try:
            public_key_from_code(self.code.text())
        except TransferError as ex:
            return self.warn(str(ex))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok = self.verify_password(self.pwd.text())
        finally:
            QApplication.restoreOverrideCursor()
        if not ok:
            self.pwd.clear()
            return self.warn("That is not your master password.")
        self.result_data = {"projects": projects, "envs": envs, "code": self.code.text().strip()}
        self.accept()


class ReceiveDialog(QDialog):
    """Shows the one-time receive code with a 15-minute countdown, then opens the transfer file."""

    def __init__(self, parent, session, copy_fn):
        super().__init__(parent)
        from transfer import TRANSFER_EXT, MAX_FAILED_ATTEMPTS
        self.session = session
        self.copy_fn = copy_fn
        self.ext = TRANSFER_EXT
        self.result_data = None
        self.setWindowTitle("Receive projects")
        self.setModal(True)
        self.resize(660, 580)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(12)
        t = QLabel("Receive projects from a colleague")
        t.setStyleSheet("font-size: 20px; font-weight: 700;")
        lay.addWidget(t)

        step1 = QLabel("<b>1.</b> Send this code to the person giving you the projects (chat is fine: "
                       "the code alone cannot open anything).")
        step1.setWordWrap(True)
        step1.setTextFormat(Qt.RichText)
        lay.addWidget(step1)
        row = QHBoxLayout()
        self.code = QLineEdit(session.code)
        self.code.setReadOnly(True)
        self.code.setFont(mono_font(10))
        self.code.setCursorPosition(0)
        self.copy_btn = QPushButton("Copy code")
        self.copy_btn.setObjectName("Primary")
        self.copy_btn.clicked.connect(lambda: self.copy_fn(session.code, "receive code"))
        row.addWidget(self.code, 1)
        row.addWidget(self.copy_btn)
        lay.addLayout(row)

        words = QLabel(f"Check words: <b style='font-size:16px; color:#1E3A8A'>{session.check_words}</b><br>"
                       "<span style='color:#475569'>The sender sees words too. Compare them (by phone or chat): "
                       "if they are different, do not import.</span>")
        words.setTextFormat(Qt.RichText)
        words.setWordWrap(True)
        lay.addWidget(words)

        self.timer_lbl = QLabel("")
        self.timer_lbl.setStyleSheet("font-size: 15px; font-weight: 700;")
        lay.addWidget(self.timer_lbl)

        step2 = QLabel("<b>2.</b> When you have their <b>.kltransfer</b> file, choose it here. Keep this window open: "
                       f"closing it, locking HARPO, 15 minutes passing or {MAX_FAILED_ATTEMPTS} wrong files "
                       "destroy the code, and the file can then never be opened by anyone.")
        step2.setWordWrap(True)
        step2.setTextFormat(Qt.RichText)
        lay.addWidget(step2)
        self.choose = QPushButton("Choose the transfer file…")
        self.choose.setObjectName("Primary")
        self.choose.setMinimumHeight(42)
        self.choose.clicked.connect(self.on_choose)
        lay.addWidget(self.choose)
        self.error = QLabel("")
        self.error.setObjectName("Error")
        self.error.setWordWrap(True)
        lay.addWidget(self.error)
        lay.addStretch(1)
        foot = QHBoxLayout()
        foot.addStretch(1)
        self.close_btn = QPushButton("Cancel and destroy the code")
        self.close_btn.setObjectName("Secondary")
        self.close_btn.clicked.connect(self.reject)
        foot.addWidget(self.close_btn)
        lay.addLayout(foot)

        self.tick = QTimer(self, interval=1000, timeout=self._update_timer)
        self.tick.start()
        self._update_timer()

    def _update_timer(self):
        left = int(self.session.remaining())
        if left <= 0:
            self.tick.stop()
            self.timer_lbl.setText("<span style='color:#B91C1C'>Expired: this code can no longer be used.</span>")
            self.timer_lbl.setTextFormat(Qt.RichText)
            self.choose.setEnabled(False)
            self.copy_btn.setEnabled(False)
            self.close_btn.setText("Close")
            self.code.setText("(destroyed)")
            if not self.error.text():
                self.error.setText(self.session._ended_message())
            return
        m, sec = divmod(left, 60)
        color = "#B45309" if left < 120 else "#166534"
        self.timer_lbl.setTextFormat(Qt.RichText)
        self.timer_lbl.setText(f"<span style='color:{color}'>Valid for {m}:{sec:02d}</span>")

    def on_choose(self):
        from transfer import TransferError
        path, _ = QFileDialog.getOpenFileName(self, "Choose the transfer file", "",
                                              f"HARPO transfer (*{self.ext});;All files (*)")
        if not path:
            return
        try:
            entries, meta = self.session.open_file(path)
        except TransferError as ex:
            self.error.setText(str(ex))
            self._update_timer()
            return
        self.result_data = (entries, meta, path)
        self.tick.stop()
        self.accept()

    def reject(self):
        self.tick.stop()
        self.session.destroy("closed")
        super().reject()


class MasterPasswordDialog(QDialog):
    """Asks for the master password again before a sensitive action."""

    def __init__(self, parent, purpose, verify):
        super().__init__(parent)
        self.verify = verify
        self.tries = 0
        self.setWindowTitle("Confirm it's you")
        self.resize(420, 200)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)
        t = QLabel(f"Enter your master password to {purpose}.")
        t.setWordWrap(True)
        lay.addWidget(t)
        self.pwd = QLineEdit()
        self.pwd.setEchoMode(QLineEdit.Password)
        self.pwd.returnPressed.connect(self.on_ok)
        lay.addWidget(self.pwd)
        self.err = QLabel("")
        self.err.setObjectName("Error")
        lay.addWidget(self.err)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("Secondary")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Continue")
        ok.setObjectName("Primary")
        ok.clicked.connect(self.on_ok)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

    def on_ok(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok = self.verify(self.pwd.text())
        finally:
            QApplication.restoreOverrideCursor()
        if ok:
            self.accept()
            return
        self.tries += 1
        self.pwd.clear()
        if self.tries >= 3:
            self.reject()
            return
        self.err.setText("That is not the master password.")


class QuickUnlockDialog(QDialog):
    """File → Windows Hello / Touch ID unlock: turn on / off, and make it the default."""

    def __init__(self, parent, name, enabled, is_default):
        super().__init__(parent)
        self.choice = None
        self.setWindowTitle(f"{name} unlock")
        self.resize(520, 330)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)
        state = ("ON" + (" · default" if is_default else "")) if enabled else "OFF"
        t = QLabel(f"<span style='font-size:18px; font-weight:700'>{name} unlock is {state}</span>")
        t.setTextFormat(Qt.RichText)
        lay.addWidget(t)
        info = QLabel("Unlock HARPO with your fingerprint or face instead of typing the master password.\n\n"
                      "• The master password is needed again only every 14 days.\n"
                      "• If the fingerprint / face doesn't work, you can always use the master password.\n"
                      "• Everything stays on this computer.")
        info.setWordWrap(True)
        lay.addWidget(info)
        if enabled:
            self.default_btn = QPushButton("✓  Default: asks automatically when HARPO opens" if is_default
                                           else "Make it the default (ask automatically when HARPO opens)")
            self.default_btn.setObjectName("DefaultOn" if is_default else "Primary")
            self.default_btn.setMinimumHeight(40)
            self.default_btn.setToolTip("Click to stop asking automatically" if is_default else "")
            self.default_btn.clicked.connect(lambda: self._pick("default_off" if is_default else "default_on"))
            lay.addWidget(self.default_btn)
        lay.addStretch(1)
        row = QHBoxLayout()
        close = QPushButton("Close")
        close.setObjectName("Secondary")
        close.clicked.connect(self.reject)
        row.addWidget(close)
        row.addStretch(1)
        btn = QPushButton("Turn off" if enabled else "Turn on")
        btn.setObjectName("Danger" if enabled else "Primary")
        btn.clicked.connect(lambda: self._pick("off" if enabled else "on"))
        row.addWidget(btn)
        lay.addLayout(row)

    def _pick(self, c):
        self.choice = c
        self.accept()


class QuickOfferDialog(QDialog):
    """Shown once, the first time HARPO finds a fingerprint reader / face camera / Touch ID."""

    def __init__(self, parent, name):
        super().__init__(parent)
        self.setWindowTitle("Easier unlocking")
        self.resize(500, 300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 24, 26, 20)
        lay.setSpacing(12)
        t = QLabel("Unlock HARPO with your fingerprint or face?")
        t.setStyleSheet("font-size: 19px; font-weight: 700;")
        t.setWordWrap(True)
        lay.addWidget(t)
        info = QLabel(f"This computer supports {name}. Turn it on and HARPO opens with a touch or a look "
                      "instead of the master password.\n\nYou'll need the master password only once every 14 days, "
                      "and it's always there as a backup.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.make_default = QCheckBox("Ask for it automatically when HARPO opens")
        self.make_default.setChecked(True)
        lay.addWidget(self.make_default)
        hint = QLabel("You can change this any time in the File menu.")
        hint.setObjectName("Hint")
        lay.addWidget(hint)
        lay.addStretch(1)
        row = QHBoxLayout()
        later = QPushButton("Not now")
        later.setObjectName("Secondary")
        later.clicked.connect(self.reject)
        on = QPushButton(f"Turn on {name}")
        on.setObjectName("Primary")
        on.setMinimumHeight(40)
        on.clicked.connect(self.accept)
        row.addWidget(later)
        row.addStretch(1)
        row.addWidget(on)
        lay.addLayout(row)


class TransferLogDialog(QDialog):
    def __init__(self, parent, log):
        super().__init__(parent)
        self.setWindowTitle("Transfer history")
        self.resize(640, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        t = QLabel("Sends, receives and merges recorded in this vault (newest first)")
        t.setObjectName("FormLabel")
        lay.addWidget(t)
        lst = QListWidget()
        for e in reversed(log or []):
            lst.addItem(f"{e.get('at', '')}   {e.get('action', ''):<16}  {e.get('detail', '')}   ({e.get('user', '')})")
        if not log:
            lst.addItem("Nothing recorded yet.")
        lay.addWidget(lst, 1)
        close = QPushButton("Close")
        close.setObjectName("Secondary")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignRight)


class ImportDialog(BaseDialog):
    """Shows what is inside an import file and how to merge it."""

    def __init__(self, parent, source_name, counts, meta=None):
        sub = f"From <b>{source_name}</b>"
        if meta and meta.get("exported_at"):
            sub += f" · exported {meta.get('exported_at')}"
            if meta.get("exported_by"):
                sub += f" by {meta.get('exported_by')}"
        super().__init__(parent, "Choose what to import", sub)
        self.resize(600, 640)
        self.ok_btn.setText("Import")
        self.body.addWidget(label("Projects to import"))
        self.list = project_list(counts)
        self.body.addWidget(self.list)
        self.body.addLayout(select_buttons(self.list))

        self.body.addWidget(label("If a server or app already exists in your vault"))
        self.m_skip = QRadioButton("Keep mine, skip the imported one (safe, default)")
        self.m_replace = QRadioButton("Replace mine with the imported one (use for a newer copy)")
        self.m_both = QRadioButton("Keep both (the imported one is marked “(imported)”)")
        self.m_skip.setChecked(True)
        for r in (self.m_skip, self.m_replace, self.m_both):
            self.body.addWidget(r)
        hint = QLabel("A matching entry = same project, environment, name and IP / host. "
                      "Nothing is deleted from your vault by importing.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        self.body.addWidget(hint)
        self.body.addStretch(1)

    def on_ok(self):
        projects = checked_projects(self.list)
        if not projects:
            return self.warn("Tick at least one project.")
        mode = "replace" if self.m_replace.isChecked() else "both" if self.m_both.isChecked() else "skip"
        self.result_data = {"projects": projects, "mode": mode}
        self.accept()


class DeleteProjectDialog(QDialog):
    """Deleting a whole project needs its name typed AND the master password or fingerprint / face."""

    def __init__(self, parent, project, servers, apps, verify_password, biometric_name=None, biometric_check=None):
        super().__init__(parent)
        self.project = project
        self.verify_password = verify_password
        self.biometric_check = biometric_check
        self.setWindowTitle(f"Delete project {project}")
        self.resize(520, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)
        t = QLabel(f"Delete the project “{project}”?")
        t.setStyleSheet("font-size: 19px; font-weight: 700;")
        t.setWordWrap(True)
        lay.addWidget(t)
        warn = QLabel(f"This permanently removes <b>{servers} server{'s' if servers != 1 else ''}</b> and "
                      f"<b>{apps} app{'s' if apps != 1 else ''}</b> of {project} (Live and UAT), with their "
                      "passwords, notes and password history.<br><br>Your automatic backups (servers.klv.bak and "
                      "the backups folder) still contain them for a few days.")
        warn.setTextFormat(Qt.RichText)
        warn.setWordWrap(True)
        warn.setStyleSheet("background:#FEF2F2; color:#7F1D1D; border:1px solid #FECACA; border-radius:8px; padding:10px;")
        lay.addWidget(warn)
        self.name = QLineEdit()
        self.name.setPlaceholderText(project)
        lay.addWidget(field("Type the project name to confirm", self.name))
        self.pwd = QLineEdit()
        self.pwd.setEchoMode(QLineEdit.Password)
        self.pwd.setPlaceholderText("Master password")
        self.pwd.returnPressed.connect(self.on_password)
        lay.addWidget(field("Confirm it's you", self.pwd))
        self.err = QLabel("")
        self.err.setObjectName("Error")
        self.err.setWordWrap(True)
        lay.addWidget(self.err)
        lay.addStretch(1)
        row = QHBoxLayout()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("Secondary")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        row.addStretch(1)
        self.bio_btn = None
        if biometric_check is not None:
            self.bio_btn = QPushButton(f"Delete with {biometric_name}")
            self.bio_btn.setObjectName("Secondary")
            self.bio_btn.clicked.connect(self.on_biometric)
            row.addWidget(self.bio_btn)
        self.del_btn = QPushButton("Delete with password")
        self.del_btn.setObjectName("DangerSolid")
        self.del_btn.clicked.connect(self.on_password)
        row.addWidget(self.del_btn)
        lay.addLayout(row)
        self.name.textChanged.connect(self._update)
        self._update()

    def _name_ok(self):
        return self.name.text().strip() == self.project

    def _update(self):
        ok = self._name_ok()
        self.del_btn.setEnabled(ok)
        if self.bio_btn is not None:
            self.bio_btn.setEnabled(ok)

    def on_password(self):
        if not self._name_ok():
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok = self.verify_password(self.pwd.text())
        finally:
            QApplication.restoreOverrideCursor()
        if ok:
            self.accept()
        else:
            self.pwd.clear()
            self.err.setText("That is not the master password.")

    def on_biometric(self):
        if not self._name_ok():
            return
        try:
            ok = self.biometric_check()
        except Exception as ex:          # cancelled or not recognised
            self.err.setText(str(ex) if str(ex) != "Cancelled." else "")
            return
        if ok:
            self.accept()
        else:
            self.err.setText("Not confirmed. Use the master password instead.")
