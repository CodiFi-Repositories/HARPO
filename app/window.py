"""HARPO main window."""
import json
from html import escape as html_escape
import os
import shutil
import sys
import time

from PySide6.QtCore import Qt, QTimer, QEvent, QEventLoop, QObject, QPoint, QSize
from PySide6.QtGui import QAction, QKeySequence, QCursor, QIcon, QPixmap, QBrush, QColor, QShortcut
from PySide6.QtWidgets import (QMainWindow, QWidget, QStackedWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QFrame, QTreeWidget, QTreeWidgetItem,
                               QScrollArea, QMenu, QMessageBox, QFileDialog, QApplication, QButtonGroup,
                               QGridLayout, QSizePolicy, QInputDialog, QToolButton)

from vault import Vault, VaultError, read_vault_file, APP_TYPE_INFO, ENVIRONMENTS, blank_entry
from widgets import (CopyChip, Tile, ClickFrame, chip, env_badge, badge, monogram, bullets, flow_widget,
                     cell, repolish, set_copy_handler, MASK, IP_MASK, FlowLayout, eye_icon, looks_like_ip)
from dialogs import (ServerDialog, AppDialog, HistoryDialog, ChangeMasterDialog, AutoLockDialog,
                     TransferExportDialog, ReceiveDialog, ImportDialog, MasterPasswordDialog,
                     QuickUnlockDialog, QuickOfferDialog, TransferLogDialog, DeleteProjectDialog)
from transfer import ReceiveSession, TransferError, export_for_code, shred, TRANSFER_EXT
from biometric import QuickUnlock, BiometricError, Cancelled, run_in_thread
from oslock import SystemLockWatcher

APP_NAME = "HARPO"
APP_VERSION = "3.6.0"
CLIPBOARD_CLEAR_SECONDS = 20
AUTO_LOCK_DEFAULT_MIN = 30          # default: lock after 30 minutes without use
AUTO_LOCK_MIN_MIN = 5               # shortest allowed
AUTO_LOCK_MAX_MIN = 16 * 60         # longest allowed: 16 hours
REVEAL_SECONDS = 30                 # how long the eye button shows IP addresses


def format_duration(minutes):
    h, m = divmod(int(minutes), 60)
    if h and m:
        return f"{h} h {m} min"
    if h:
        return f"{h} hour{'s' if h != 1 else ''}"
    return f"{m} min"

# server table columns: (key, title, width) - width None = stretch
COLS = [("env", "ENV", 58), ("name", "SERVER", 150), ("ips", "PRIVATE / PUBLIC IP", 184),
        ("login", "LOGIN", 132), ("modules", "MODULES RUNNING", None), ("notes", "NOTES", None)]
STRETCH_MIN = 190
MORE_W = 118


def resource(rel):
    base = getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    return os.path.join(base, rel)


def data_dir():
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    d = os.path.join(base, "HARPO")
    if not os.path.isdir(d):
        _bring_over_keylocker_data(os.path.join(base, "KeyLocker"), d)
    os.makedirs(d, exist_ok=True)
    return d


def _bring_over_keylocker_data(old, new):
    """HARPO was called KeyLocker up to 3.5.5. On first start, copy (never move) the old
    data folder - vault, backups, settings, fingerprint/face setup - so nothing is lost.
    The old folder is left untouched as an extra backup."""
    if not os.path.isdir(old):
        return
    try:
        shutil.copytree(old, new)
    except OSError:
        shutil.rmtree(new, ignore_errors=True)   # half copy: start clean, old data stays in place
        return
    sp = os.path.join(new, "settings.json")
    try:
        with open(sp, encoding="utf-8") as f:
            data = json.load(f)
        vp = data.get("vault_path")
        if vp and os.path.normcase(os.path.abspath(vp)).startswith(os.path.normcase(os.path.abspath(old)) + os.sep):
            data["vault_path"] = os.path.join(new, os.path.relpath(vp, old))
        data["migrated_from_keylocker"] = old
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except (OSError, ValueError):
        pass


class Settings:
    def __init__(self):
        self.path = os.path.join(data_dir(), "settings.json")
        try:
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}

    def get(self, k, default=None):
        return self.data.get(k, default)

    def set(self, k, v):
        self.data[k] = v
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
        except OSError:
            pass


class ActivityFilter(QObject):
    def __init__(self, win):
        super().__init__()
        self.win = win

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Wheel):
            self.win.last_activity = time.time()
            self.win._prompt_if_returned()
        elif t == QEvent.WindowActivate:
            self.win._prompt_if_returned()
        return False


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(resource("assets/icon.png")))
        self.resize(1360, 860)
        self.setMinimumSize(1000, 620)
        self.settings = Settings()
        self.vault = Vault(self._initial_vault_path())
        self.last_activity = time.time()
        self.kind = "server"
        self.filter = (None, None)
        self.selected_id = None
        self.row_widgets = {}
        self.expanded = set()          # entries whose "Show more" is open
        self.last_entry_id = None
        self.revealed = {}             # entry id -> time until its IPs stay visible
        self.reveal_all_until = 0      # eye button "show all IPs"
        self.receive_session = None    # one-time key while receiving a transfer
        self.quick = QuickUnlock(self.settings)
        self.quick_available = False   # becomes True if fingerprint / face hardware is found
        self._pending_project = None
        self._auto_quick_prompt = True   # ask for fingerprint / face automatically when the app starts
        self._prompt_on_return = False   # after Lock / auto-lock: ask as soon as the person comes back
        self._locked_at = 0.0
        self._unlock_prompt = None       # shows the fingerprint / face popup on the current unlock screen
        self.os_lock = SystemLockWatcher()   # locks HARPO when the computer is locked or sleeps
        self.os_lock.start_mac()
        self._click_timer = QTimer(self, singleShot=True, timeout=self._open_pending_project)
        self._clip_value = None
        self._clip_timer = QTimer(self, singleShot=True, timeout=self._clear_clipboard)
        self._search_timer = QTimer(self, singleShot=True, interval=180, timeout=self.refresh_view)
        set_copy_handler(self.copy)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.unlock_page = QWidget()
        self.main_page = self._build_main()
        self.stack.addWidget(self.unlock_page)
        self.stack.addWidget(self.main_page)

        self.toast = QLabel(self)
        self.toast.setObjectName("Toast")
        self.toast.hide()
        self._toast_timer = QTimer(self, singleShot=True, timeout=self.toast.hide)

        self._build_menu()
        self.activity = ActivityFilter(self)
        QApplication.instance().installEventFilter(self.activity)
        QTimer(self, interval=1000, timeout=self._auto_lock_check).start()
        self.show_unlock()
        QTimer.singleShot(400, self._detect_quick_unlock)

    # ================= vault location =================
    def _initial_vault_path(self):
        saved = self.settings.get("vault_path")
        if saved and os.path.exists(saved):
            return saved
        default = os.path.join(data_dir(), "servers.klv")
        if not os.path.exists(default):
            # bring over a vault from the earlier HARPO versions, if present
            for old in (r"C:\KeyLocker\app\servers.klv", r"C:\KeyLocker\source\dist\servers.klv"):
                if os.path.exists(old):
                    try:
                        shutil.copy2(old, default)
                        self.settings.set("migrated_from", old)
                    except OSError:
                        pass
                    break
        return default

    def set_vault_path(self, path):
        self.vault.lock()
        self.vault = Vault(path)
        self.settings.set("vault_path", path)
        self.show_unlock()

    # ================= menu =================
    def _build_menu(self):
        mb = self.menuBar()
        m = mb.addMenu("&File")
        self.act_add_server = QAction("New server…", self, shortcut=QKeySequence("Ctrl+N"), triggered=self.add_server)
        self.act_add_app = QAction("New app…", self, shortcut=QKeySequence("Ctrl+Shift+N"), triggered=self.add_app)
        m.addAction(self.act_add_server)
        m.addAction(self.act_add_app)
        m.addSeparator()
        m.addAction(QAction("Receive from another HARPO…", self, shortcut=QKeySequence("Ctrl+R"),
                            triggered=self.receive_transfer))
        m.addAction(QAction("Send projects to another HARPO…", self, shortcut=QKeySequence("Ctrl+E"),
                            triggered=lambda: self.export_projects()))
        m.addAction(QAction("Merge another vault file…", self, triggered=self.merge_vault_file))
        m.addAction(QAction("Save a copy of the whole vault…", self, triggered=self.save_copy))
        m.addAction(QAction("Open another vault file…", self, triggered=self.open_vault))
        m.addSeparator()
        m.addAction(QAction("Change master password…", self, triggered=self.change_master))
        self.act_quick = QAction("Fingerprint / face unlock…", self, triggered=self.quick_unlock_settings)
        self.act_quick.setVisible(False)          # shown only when the hardware exists
        m.addAction(self.act_quick)
        m.addAction(QAction("Auto-lock time…", self, triggered=self.auto_lock_settings))
        m.addAction(QAction("Lock", self, shortcut=QKeySequence("Ctrl+L"), triggered=self.lock))
        m.addSeparator()
        m.addAction(QAction("Quit", self, shortcut=QKeySequence.Quit, triggered=self.close))
        h = mb.addMenu("&Help")
        h.addAction(QAction("Where is my data?", self, triggered=self.show_data_location))
        h.addAction(QAction("Transfer history…", self, triggered=self.show_transfer_log))
        h.addAction(QAction("About HARPO", self, triggered=self.about))
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: self.search.setFocus())
        QShortcut(QKeySequence("Escape"), self, activated=lambda: self.search.clear())

    ALWAYS_ENABLED = ("Quit", "Open another vault file…", "Where is my data?", "About HARPO")

    def _set_unlocked_actions(self, on):
        self.menuBar().setEnabled(True)
        for a in self.menuBar().actions():
            for sub in a.menu().actions():
                if sub.text() not in self.ALWAYS_ENABLED:
                    sub.setEnabled(on)

    # ================= fingerprint / face (quick unlock) =================
    def _detect_quick_unlock(self):
        """Looks for a fingerprint reader / face camera / Touch ID in the background."""
        if self.quick.backend is None:
            return
        waiter = run_in_thread(self.quick.backend.available)

        def check():
            done, result, _err = waiter()
            if not done:
                QTimer.singleShot(150, check)
                return
            self.quick_available = bool(result)
            self.act_quick.setVisible(self.quick_available)
            self.act_quick.setText(f"{self.quick.backend.name} unlock…" if self.quick_available else self.act_quick.text())
            if self.quick_available and not self.vault.is_unlocked:
                self.show_unlock()                # adds the fingerprint / face button
            elif self.quick_available and self.vault.is_unlocked:
                self._maybe_offer_quick()
        check()

    def _run_blocking(self, fn, *args):
        """Runs a Windows Hello / Touch ID call in the background while the window stays responsive."""
        waiter = run_in_thread(fn, *args)
        loop = QEventLoop()
        timer = QTimer(interval=60)

        def poll():
            if waiter()[0]:
                loop.quit()
        timer.timeout.connect(poll)
        timer.start()
        loop.exec()
        timer.stop()
        _done, result, error = waiter()
        if error is not None:
            raise error
        return result

    def _can_quick_unlock(self):
        return (self.quick_available and self.vault.exists()
                and self.quick.blocked_reason(self.vault.path) is None)

    @property
    def quick_default(self):
        """Ask for fingerprint / face automatically when HARPO opens (the user's choice)."""
        return bool(self.settings.get("quick_default", False))

    def quick_unlock_settings(self):
        if not (self.vault.is_unlocked and self.quick_available):
            return
        name = self.quick.backend.name
        enabled = self.quick.is_enabled(self.vault.path)
        d = QuickUnlockDialog(self, name, enabled, enabled and self.quick_default)
        if not d.exec():
            return
        if d.choice == "off":
            self.quick.disable(self.vault.path)
            self.flash(f"{name} unlock is off.")
        elif d.choice in ("default_on", "default_off"):
            self.settings.set("quick_default", d.choice == "default_on")
            self.flash(f"{name} is now the default." if d.choice == "default_on"
                       else "HARPO will no longer ask automatically.")
        elif d.choice == "on":
            if self._confirm_master("turn on fingerprint / face unlock"):
                self._enable_quick(make_default=self.quick_default)

    def _enable_quick(self, make_default):
        name = self.quick.backend.name
        try:
            self._run_blocking(self.quick.enable, self.vault)
        except Cancelled:
            return False
        except Exception as ex:
            QMessageBox.warning(self, APP_NAME, f"{name} could not be turned on:\n{ex}")
            return False
        self.settings.set("quick_default", bool(make_default))
        self.vault.log_event("quick unlock on", name)
        self._safe_save()
        QMessageBox.information(self, APP_NAME, f"{name} unlock is on.\n\nNext time, unlock with your fingerprint "
                                                f"or face. You'll need the master password only every 14 days.")
        return True

    def _maybe_offer_quick(self):
        """Once per computer: offer fingerprint / face right after the first sign-in."""
        if (not self.quick_available or not self.vault.is_unlocked or self.settings.get("quick_offer_done")
                or self.quick.is_enabled(self.vault.path) or QApplication.activeModalWidget() is not None):
            return
        self.settings.set("quick_offer_done", True)
        d = QuickOfferDialog(self, self.quick.backend.name)
        if d.exec():
            self._enable_quick(make_default=d.make_default.isChecked())

    def _try_quick_unlock(self, err_label=None, on_fail=None):
        if not self._can_quick_unlock():
            return False
        self._prompt_on_return = False          # after a cancel: master password, no popup loop
        if err_label is not None:
            err_label.setText(f"Waiting for {self.quick.backend.name}…")
        problem = None
        try:
            key = self._run_blocking(self.quick.unlock_key, self.vault.path)
            self.vault.unlock_with_key(key)
        except Cancelled:
            problem = ""
        except (BiometricError, VaultError) as ex:
            if isinstance(ex, VaultError):
                self.quick.disable(self.vault.path)
            problem = (str(ex) if isinstance(ex, BiometricError)
                       else "Fingerprint / face unlock was switched off. Please use the master password.")
        except Exception as ex:
            problem = f"{self.quick.backend.name} didn't work: {ex}"
        if problem is not None:
            if err_label is not None:
                err_label.setText(problem)
            if on_fail is not None:
                on_fail()                       # show the master password field
            return False
        self.on_unlocked(by_password=False)
        return True

    RETURN_GRACE_SECONDS = 4

    def _prompt_if_returned(self):
        """After Lock / auto-lock with fingerprint / face as the default: show the popup as soon as
        the person is back (mouse, keyboard or switching to HARPO) - no button to click.
        Not in the first seconds after locking, so a face camera can't unlock it again at once."""
        if (not self._prompt_on_return or self.vault.is_unlocked or self._unlock_prompt is None
                or time.time() - self._locked_at < self.RETURN_GRACE_SECONDS
                or QApplication.activeModalWidget() is not None):
            return
        self._prompt_on_return = False
        QTimer.singleShot(0, self._unlock_prompt)

    def _confirm_master(self, purpose):
        """Asks for the master password again before sensitive actions."""
        d = MasterPasswordDialog(self, purpose, self.vault.verify_password)
        return bool(d.exec())

    # ================= unlock screen =================
    def show_unlock(self):
        self._set_unlocked_actions(False)
        old = self.unlock_page
        page = QWidget()
        page.setObjectName("Page")
        outer = QVBoxLayout(page)
        outer.addStretch(1)
        card = QFrame()
        card.setObjectName("UnlockCard")
        card.setFixedWidth(440)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(36, 32, 36, 28)
        lay.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(QPixmap(resource("assets/icon.png")).scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        title = QLabel(APP_NAME)
        title.setObjectName("UnlockTitle")
        title.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        lay.addWidget(title)
        creating = not self.vault.exists()
        quick_ready = (not creating and self.quick_available and self.quick.is_enabled(self.vault.path)
                       and self.quick.blocked_reason(self.vault.path) is None)
        bio_first = quick_ready and self.quick_default
        if creating:
            text = "Create a master password for your new vault.\nIf you forget it, the data cannot be recovered."
        elif bio_first:
            text = ("Touch the fingerprint reader or look at the camera." if self.quick.backend.name == "Windows Hello"
                    else "Touch the Touch ID button.")
        else:
            text = "Enter your master password to unlock."
        msg = QLabel(text)
        msg.setObjectName("Muted")
        msg.setAlignment(Qt.AlignCenter)
        msg.setWordWrap(True)
        lay.addWidget(msg)
        if self.settings.get("migrated_from") and not creating and not self.settings.get("migrated_shown"):
            info = QLabel(f"Your vault from {self.settings.get('migrated_from')} was brought over. "
                          "Unlock it with your usual master password.")
            info.setWordWrap(True)
            info.setStyleSheet("background:#EFF5FF; border-radius:8px; padding:8px; color:#1E3A8A;")
            lay.addWidget(info)
            self.settings.set("migrated_shown", True)
        lay.addSpacing(6)
        quick_btn = None
        if quick_ready:
            quick_btn = QPushButton(f"  {self.quick.backend.action}")
            quick_btn.setObjectName("Biometric" if bio_first else "Secondary")
            quick_btn.setMinimumHeight(48 if bio_first else 42)
        if bio_first:
            lay.addWidget(quick_btn)
        pwd = QLineEdit()
        pwd.setEchoMode(QLineEdit.Password)
        pwd.setPlaceholderText("Master password")
        pwd.setMinimumHeight(40)
        lay.addWidget(pwd)
        confirm = QLineEdit()
        confirm.setEchoMode(QLineEdit.Password)
        confirm.setPlaceholderText("Confirm master password")
        confirm.setMinimumHeight(40)
        confirm.setVisible(creating)
        lay.addWidget(confirm)
        err = QLabel("")
        err.setObjectName("Error")
        err.setWordWrap(True)
        lay.addWidget(err)
        btn = QPushButton("Create vault" if creating else ("Unlock with master password" if bio_first else "Unlock"))
        btn.setObjectName("Secondary" if bio_first else "Primary")
        btn.setMinimumHeight(42)
        lay.addWidget(btn)
        if quick_btn is not None and not bio_first:
            lay.addWidget(quick_btn)
        if (not creating and self.quick_available and self.quick.is_enabled(self.vault.path)
                and not quick_ready):
            note = QLabel(self.quick.blocked_reason(self.vault.path))
            note.setObjectName("Hint")
            note.setWordWrap(True)
            note.setAlignment(Qt.AlignCenter)
            lay.addWidget(note)
        pw_link = None
        if bio_first:
            # fingerprint / face first; the master password is one click away (and appears by itself
            # if the fingerprint / face doesn't work)
            pwd.hide()
            btn.hide()
            pw_link = QPushButton("Use master password instead")
            pw_link.setObjectName("Link")
            lay.addWidget(pw_link, 0, Qt.AlignCenter)

        def show_password():
            pwd.show()
            btn.show()
            if pw_link is not None:
                pw_link.hide()
            pwd.setFocus()
        if pw_link is not None:
            pw_link.clicked.connect(show_password)
        if quick_btn is not None:
            quick_btn.clicked.connect(lambda: self._try_quick_unlock(err, on_fail=show_password))
        other = QPushButton("Open an existing vault file…" if creating else "Use a different vault file…")
        other.setObjectName("Link")
        other.clicked.connect(self.open_vault)
        lay.addWidget(other, 0, Qt.AlignCenter)
        path_lbl = QLabel(self.vault.path)
        path_lbl.setObjectName("Hint")
        path_lbl.setAlignment(Qt.AlignCenter)
        path_lbl.setWordWrap(True)
        lay.addWidget(path_lbl)

        def submit():
            err.setText("Working…")
            QApplication.processEvents()
            try:
                if creating:
                    if pwd.text() != confirm.text():
                        raise VaultError("The passwords do not match.")
                    self.vault.create(pwd.text())
                else:
                    self.vault.unlock(pwd.text())
            except VaultError as ex:
                err.setText(str(ex))
                pwd.clear()
                confirm.clear()
                pwd.setFocus()
                return
            self.on_unlocked()

        btn.clicked.connect(submit)
        pwd.returnPressed.connect(submit if not creating else confirm.setFocus)
        confirm.returnPressed.connect(submit)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)
        self.stack.insertWidget(0, page)
        self.stack.removeWidget(old)
        old.deleteLater()
        self.unlock_page = page
        self.stack.setCurrentWidget(page)
        self._unlock_prompt = ((lambda: self.isVisible() and not self.vault.is_unlocked
                                and self.stack.currentWidget() is page
                                and self._try_quick_unlock(err, on_fail=show_password)) if bio_first else None)
        if not bio_first:
            QTimer.singleShot(50, pwd.setFocus)
        if bio_first and self._auto_quick_prompt:
            # Asked automatically when HARPO opens and when the computer is unlocked again;
            # never right after "Lock" (a face camera would unlock it again while you're still there).
            self._auto_quick_prompt = False
            QTimer.singleShot(350, lambda: self.isVisible() and not self.vault.is_unlocked
                              and self.stack.currentWidget() is page
                              and self._try_quick_unlock(err, on_fail=show_password))

    def on_unlocked(self, by_password=True):
        if by_password:
            self.quick.master_password_used(self.vault.path)
        self._set_unlocked_actions(True)
        self.settings.set("vault_path", self.vault.path)
        self.last_activity = time.time()
        self.search.clear()
        self.kind = "server"
        projects = self.vault.projects()
        start = self.active_project or (projects[0] if projects else None)
        envs = [e for e in ENVIRONMENTS if start and (self.vault.servers(start, e) or self.vault.apps(start, e))] or ["Live"]
        self.filter = (start, envs[0]) if start else (None, None)
        self.expanded = set()
        self.revealed, self.reveal_all_until = {}, 0
        self.refresh_all()
        self.stack.setCurrentWidget(self.main_page)
        if by_password:
            QTimer.singleShot(500, self._maybe_offer_quick)   # once: "turn on fingerprint / face?"

    # ================= main layout =================
    def _build_main(self):
        page = QWidget()
        page.setObjectName("Page")
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        top = QFrame()
        top.setObjectName("TopBar")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(18, 10, 18, 10)
        tl.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(QPixmap(resource("assets/icon.png")).scaled(26, 26, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        title = QLabel(APP_NAME)
        title.setObjectName("AppTitle")
        title.setMinimumWidth(110)
        self.scope_btn = QPushButton()
        self.scope_btn.setObjectName("ScopePill")
        self.scope_btn.setCursor(Qt.PointingHandCursor)
        self.scope_btn.clicked.connect(self._scope_clicked)
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._on_search_changed)
        add = QPushButton("+  Add")
        add.setObjectName("Primary")
        add_menu = QMenu(add)
        add_menu.addAction("Server…", self.add_server)
        add_menu.addAction("App (Keycloak, ArgoCD, Redis, DB…)…", self.add_app)
        add.setMenu(add_menu)
        lock = QPushButton("Lock")
        lock.setObjectName("Ghost")
        lock.clicked.connect(self.lock)
        tl.addWidget(icon)
        tl.addWidget(title)
        tl.addWidget(self.scope_btn)
        tl.addWidget(self.search, 1)
        tl.addWidget(add)
        tl.addWidget(lock)
        v.addWidget(top)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        side = QWidget()
        side.setFixedWidth(250)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        self.tree = QTreeWidget()
        self.tree.setObjectName("Sidebar")
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setRootIsDecorated(True)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.itemClicked.connect(self._on_tree_click)
        self.tree.itemDoubleClicked.connect(self._on_tree_double_click)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        sl.addWidget(self.tree, 1)
        hint = QLabel("Double-click a project to make it active")
        hint.setObjectName("SidebarHint")
        hint.setWordWrap(True)
        sl.addWidget(hint)
        self.side_foot = QPushButton("Offline · encrypted")
        self.side_foot.setObjectName("SidebarFoot")
        self.side_foot.setCursor(Qt.PointingHandCursor)
        self.side_foot.setToolTip("Click to change the auto-lock time")
        self.side_foot.clicked.connect(self.auto_lock_settings)
        sl.addWidget(self.side_foot)
        body.addWidget(side)

        content = QWidget()
        content.setObjectName("Content")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(22, 18, 22, 14)
        cl.setSpacing(14)

        self.header = QWidget()
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(0, 0, 0, 0)
        tv = QVBoxLayout()
        tv.setSpacing(2)
        self.crumb = QLabel()
        self.crumb.setObjectName("Crumb")
        self.crumb.setTextFormat(Qt.RichText)
        self.page_title = QLabel()
        self.page_title.setObjectName("PageTitle")
        tv.addWidget(self.crumb)
        tv.addWidget(self.page_title)
        hl.addLayout(tv)
        hl.addStretch(1)
        self.eye_all_btn = QToolButton()
        self.eye_all_btn.setObjectName("EyeAll")
        self.eye_all_btn.setCursor(Qt.PointingHandCursor)
        self.eye_all_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.eye_all_btn.setIconSize(QSize(18, 18))
        self.eye_all_btn.setAutoRaise(True)
        self.eye_all_btn.clicked.connect(self.toggle_reveal_all)
        hl.addWidget(self.eye_all_btn, 0, Qt.AlignBottom)
        self.expand_all_btn = QPushButton("Show all details")
        self.expand_all_btn.setObjectName("Link")
        self.expand_all_btn.clicked.connect(self._toggle_all)
        hl.addWidget(self.expand_all_btn, 0, Qt.AlignBottom)
        seg = QFrame()
        seg.setObjectName("Segment")
        sg = QHBoxLayout(seg)
        sg.setContentsMargins(3, 3, 3, 3)
        sg.setSpacing(2)
        self.seg_servers = QPushButton("Servers")
        self.seg_apps = QPushButton("Apps")
        grp = QButtonGroup(self)
        for b, k in ((self.seg_servers, "server"), (self.seg_apps, "app")):
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumWidth(120)
            grp.addButton(b)
            sg.addWidget(b)
            b.clicked.connect(lambda _=False, kk=k: self.set_kind(kk))
        hl.addWidget(seg, 0, Qt.AlignBottom)
        cl.addWidget(self.header)

        self.list_scroll = QScrollArea()
        self.list_scroll.setWidgetResizable(True)
        cl.addWidget(self.list_scroll, 1)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        cl.addWidget(self.status)
        body.addWidget(content, 1)
        v.addLayout(body, 1)
        return page

    # ================= active project (like a default schema) =================
    @property
    def active_project(self):
        p = self.settings.get("active_project")
        return p if p and self.vault.is_unlocked and p in self.vault.projects() else None

    def set_active_project(self, project):
        self.settings.set("active_project", project)
        self._update_scope()
        if project:
            self.flash(f"“{project}” is now the active project. Search looks only in it.")
        else:
            self.flash("Search now looks in all projects.")
        self.refresh_all()

    def _update_scope(self):
        p = self.active_project
        if p:
            self.scope_btn.setObjectName("ScopePill")
            self.scope_btn.setText(f"In: {p}   ✕")
            self.scope_btn.setToolTip("Search looks only in this project. Click to search all projects.")
            self.search.setPlaceholderText(f"Search in {p}: servers, IPs, modules, apps, notes…   (Ctrl+F)")
        else:
            self.scope_btn.setObjectName("ScopePillOff")
            self.scope_btn.setText("All projects")
            self.scope_btn.setToolTip("Double-click a project in the left panel to search only in it.")
            self.search.setPlaceholderText("Search all projects: servers, IPs, modules, apps, notes…   (Ctrl+F)")
        repolish(self.scope_btn)

    def _scope_clicked(self):
        if self.active_project:
            self.set_active_project(None)
        else:
            self.flash("Double-click a project on the left to make it active.")

    # ================= sidebar =================
    def refresh_tree(self, matches=None):
        self.tree.clear()
        active = self.active_project
        open_project = self.filter[0]
        if matches is not None:
            open_projects = {e["project"] for e in self.vault.entries if e["id"] in matches}
        else:
            open_projects = {open_project} if open_project else set()
        normal = self.tree.font()
        bold = self.tree.font()
        bold.setBold(True)
        amber_bg, amber_fg = QBrush(QColor("#FDE68A")), QBrush(QColor("#713F12"))
        current = None
        for p in self.vault.projects():
            is_active = p == active
            pitem = QTreeWidgetItem([f"{p}" + ("    ● active" if is_active else "")])
            pitem.setData(0, Qt.UserRole, ("project", p, None, None))
            pitem.setFont(0, bold if is_active else normal)
            pitem.setForeground(0, QBrush(QColor("#FFFFFF" if is_active else "#C8D3E3")))
            pitem.setToolTip(0, "Active project: search looks only here" if is_active
                             else "Double-click to make this the active project")
            self.tree.addTopLevelItem(pitem)
            envs = ENVIRONMENTS + sorted({e["env"] for e in self.vault.entries if e["project"] == p} - set(ENVIRONMENTS))
            for env in envs:
                servers = self.vault.servers(p, env)
                apps = self.vault.apps(p, env)
                if not servers and not apps and env not in ENVIRONMENTS:
                    continue
                eitem = QTreeWidgetItem([env.upper()])
                eitem.setData(0, Qt.UserRole, ("env", p, env, None))
                f = self.tree.font()
                f.setBold(True)
                f.setPointSizeF(max(f.pointSizeF() - 2, 8))
                eitem.setFont(0, f)
                eitem.setForeground(0, QBrush(QColor("#FCA5A5" if env == "Live" else "#93C5FD")))
                eitem.setFlags(eitem.flags() & ~Qt.ItemIsSelectable)
                pitem.addChild(eitem)
                for kind, items, label in (("server", servers, "Servers"), ("app", apps, "Apps")):
                    if matches is not None:
                        n = sum(1 for e in items if e["id"] in matches)
                        it = QTreeWidgetItem([f"{label}    {n}"])
                        if n:
                            it.setBackground(0, amber_bg)
                            it.setForeground(0, amber_fg)
                        else:
                            it.setForeground(0, QBrush(QColor("#8FA3C0")))
                    else:
                        it = QTreeWidgetItem([f"{label}    {len(items)}"])
                        it.setForeground(0, QBrush(QColor("#C8D3E3")))
                    it.setData(0, Qt.UserRole, ("leaf", p, env, kind))
                    eitem.addChild(it)
                    if self.filter == (p, env) and self.kind == kind and matches is None:
                        current = it
                eitem.setExpanded(True)
            pitem.setExpanded(p in open_projects)          # only the selected project is opened
        if not self.vault.entries:
            empty = QTreeWidgetItem(["No projects yet"])
            empty.setFlags(Qt.NoItemFlags)
            self.tree.addTopLevelItem(empty)
        if current:
            self.tree.setCurrentItem(current)
        else:
            self.tree.clearSelection()

    def _on_tree_click(self, item):
        data = item.data(0, Qt.UserRole)
        if not data:
            return
        typ, p, env, kind = data
        if typ == "env":
            return
        if typ == "project":
            # Wait for the double-click time before redrawing the panel: redrawing at once
            # moved/replaced the item under the mouse, so the second click of a double-click
            # never arrived (bug in 3.3).
            self._pending_project = p
            self._click_timer.start(QApplication.doubleClickInterval() + 30)
            return
        # redraw after Qt has finished handling the click (the clicked item is rebuilt)
        QTimer.singleShot(0, lambda: self._open_leaf(p, env, kind))

    def _open_leaf(self, p, env, kind):
        if not self.vault.is_unlocked:
            return
        self._clear_search_silently()
        self.filter = (p, env)
        self.kind = kind
        self.refresh_all()

    def _open_project(self, p):
        self._clear_search_silently()
        envs = [e for e in ENVIRONMENTS if self.vault.servers(p, e) or self.vault.apps(p, e)] or ["Live"]
        if self.filter[0] != p:
            self.filter = (p, envs[0])
        self.refresh_all()

    def _open_pending_project(self):
        p, self._pending_project = self._pending_project, None
        if p and self.vault.is_unlocked:
            self._open_project(p)

    def _on_tree_double_click(self, item):
        data = item.data(0, Qt.UserRole)
        if not data or data[0] != "project":
            return
        self._click_timer.stop()
        self._pending_project = None
        p = data[1]
        self._clear_search_silently()
        envs = [e for e in ENVIRONMENTS if self.vault.servers(p, e) or self.vault.apps(p, e)] or ["Live"]
        if self.filter[0] != p:
            self.filter = (p, envs[0])
        self.set_active_project(None if self.active_project == p else p)

    def _tree_menu(self, pos):
        item = self.tree.itemAt(pos)
        data = item.data(0, Qt.UserRole) if item else None
        if not data:
            return
        project = data[1]
        m = QMenu(self)
        if self.active_project == project:
            m.addAction("Stop using as active project", lambda: self.set_active_project(None))
        else:
            m.addAction(f"Set “{project}” as active project", lambda: self.set_active_project(project))
        m.addSeparator()
        m.addAction(f"Send “{project}” to another HARPO…", lambda: self.export_projects([project]))
        m.addSeparator()
        m.addAction(f"Delete project “{project}”…", lambda: self.delete_project(project))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def delete_project(self, project):
        if not self.vault.is_unlocked or project not in self.vault.projects():
            return
        servers = len(self.vault.servers(project))
        apps = len(self.vault.apps(project))
        bio_name, bio_check = None, None
        if self.quick_available and self.quick.is_enabled(self.vault.path):
            bio_name = self.quick.backend.name
            bio_check = lambda: self._run_blocking(self.quick.confirm_owner, self.vault.path, self.vault.key_bytes())
        d = DeleteProjectDialog(self, project, servers, apps, self.vault.verify_password, bio_name, bio_check)
        if not d.exec():
            return
        removed = self.vault.delete_project(project)
        if self.settings.get("active_project") == project:
            self.settings.set("active_project", None)
        left = self.vault.projects()
        if self.filter[0] == project:
            self.filter = (left[0], "Live") if left else (None, None)
        self.expanded = {i for i in self.expanded if self.vault.find(i)}
        self.vault.log_event("deleted project", f"{project}: {removed[0]} servers, {removed[1]} apps")
        self._saved(None, f"Project “{project}” deleted.")

    def _clear_search_silently(self):
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._set_search_style(False)

    def set_kind(self, kind):
        self.kind = kind
        self.refresh_all()

    # ================= views =================
    def refresh_all(self):
        self._update_scope()
        if not self.search.text().strip():
            self.refresh_tree()
        self.refresh_view()

    def _on_search_changed(self, text):
        self._set_search_style(bool(text.strip()))
        self._search_timer.start()

    def _set_search_style(self, on):
        self.search.setProperty("active", "true" if on else "false")
        repolish(self.search)

    def refresh_view(self):
        if not self.vault.is_unlocked:
            return
        text = self.search.text().strip()
        self.row_widgets = {}
        if text:
            self.header.hide()
            self._show_search(text)
        else:
            self.header.show()
            self.refresh_tree()
            self._show_browse()

    def _visible_ids(self):
        return list(self.row_widgets.keys())

    def _toggle_all(self):
        ids = self._visible_ids()
        if ids and all(i in self.expanded for i in ids):
            self.expanded -= set(ids)
        else:
            self.expanded |= set(ids)
        self.refresh_view()

    def _show_browse(self):
        p, env = self.filter
        servers = self.vault.servers(p, env)
        apps = self.vault.apps(p, env)
        env_html = ""
        if env:
            color = "#9F1C1C" if env == "Live" else "#1E40AF"
            env_html = f"  /  <span style='color:{color}; font-weight:600'>{env}</span>"
        star = "  <span style='color:#B45309'>● active</span>" if p and p == self.active_project else ""
        self.crumb.setText(f"{p or 'All projects'}{env_html}{star}")
        self.page_title.setText("Servers" if self.kind == "server" else "Apps")
        self.seg_servers.setText(f"Servers · {len(servers)}")
        self.seg_apps.setText(f"Apps · {len(apps)}")
        (self.seg_servers if self.kind == "server" else self.seg_apps).setChecked(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(14)
        if not self.vault.entries:
            lay.addWidget(self._empty_state())
        elif self.kind == "server":
            lay.addWidget(self._server_table(servers, show_env=env is None))
        else:
            lay.addWidget(self._app_grid(apps))
        lay.addStretch(1)
        self.list_scroll.setWidget(page)
        items = servers if self.kind == "server" else apps
        all_open = items and all(e["id"] in self.expanded for e in items)
        self.expand_all_btn.setText("Hide all details" if all_open else "Show all details")
        self.expand_all_btn.setVisible(bool(items))
        shown = self._is_revealed()
        self.eye_all_btn.setIcon(eye_icon(open_eye=not shown))
        self.eye_all_btn.setText(" Hide IPs" if shown else " Show IPs")
        self.eye_all_btn.setToolTip("Hide all IP addresses" if shown
                                    else f"Show all IP addresses for {REVEAL_SECONDS} seconds")
        self.eye_all_btn.setVisible(bool(items))
        self.status.setText(f"{len(servers)} servers · {len(apps)} apps in this view   ·   Click any IP, username or "
                            f"password to copy it. “Show more” opens the full details.")

    def _empty_state(self):
        box = QFrame()
        box.setObjectName("Card")
        l = QVBoxLayout(box)
        l.setContentsMargins(30, 30, 30, 30)
        t = QLabel("Your vault is empty")
        t.setObjectName("PageTitle")
        m = QLabel("Add your first server or app, or receive projects from a colleague's HARPO.")
        m.setObjectName("Muted")
        row = QHBoxLayout()
        for text, fn, obj in (("+ Add server", self.add_server, "Primary"), ("+ Add app", self.add_app, "Secondary"),
                              ("Receive from another HARPO…", self.receive_transfer, "Secondary")):
            b = QPushButton(text)
            b.setObjectName(obj)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        l.addWidget(t)
        l.addWidget(m)
        l.addSpacing(8)
        l.addLayout(row)
        return box

    # ---------- IP masking (eye button) ----------
    def _is_revealed(self, entry_id=None):
        now = time.time()
        return now < self.reveal_all_until or (entry_id is not None and self.revealed.get(entry_id, 0) > now)

    def _ip(self, value, entry_id, only_if_ip=False):
        """IP addresses are always shown masked unless the eye button was pressed."""
        if not value or self._is_revealed(entry_id):
            return value
        if only_if_ip and not looks_like_ip(value):
            return value
        return IP_MASK

    def _eye_button(self, entry_id=None, text=""):
        shown = self._is_revealed(entry_id)
        b = QToolButton()
        b.setObjectName("EyeBtn")
        b.setCursor(Qt.PointingHandCursor)
        b.setIcon(eye_icon(open_eye=not shown))
        b.setIconSize(QSize(18, 18))
        if text:
            b.setText(text)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        b.setToolTip("Hide IP addresses" if shown else f"Show IP addresses for {REVEAL_SECONDS} seconds")
        b.setAutoRaise(True)
        if entry_id is None:
            b.clicked.connect(self.toggle_reveal_all)
        else:
            b.clicked.connect(lambda: self.toggle_reveal(entry_id))
        return b

    def toggle_reveal(self, entry_id):
        if self._is_revealed(entry_id):
            self.revealed.pop(entry_id, None)
            if time.time() < self.reveal_all_until:
                self.reveal_all_until = 0
        else:
            self.revealed[entry_id] = time.time() + REVEAL_SECONDS
        self._refresh_keep_scroll()

    def toggle_reveal_all(self):
        if time.time() < self.reveal_all_until:
            self.reveal_all_until = 0
            self.revealed = {}
        else:
            self.reveal_all_until = time.time() + REVEAL_SECONDS
        self._refresh_keep_scroll()

    def _expire_reveals(self):
        now = time.time()
        expired = [k for k, t in self.revealed.items() if t <= now]
        changed = bool(expired) or (self.reveal_all_until and now >= self.reveal_all_until)
        for k in expired:
            self.revealed.pop(k, None)
        if self.reveal_all_until and now >= self.reveal_all_until:
            self.reveal_all_until = 0
        if changed and self.vault.is_unlocked:
            self._refresh_keep_scroll()

    def _refresh_keep_scroll(self):
        bar = self.list_scroll.verticalScrollBar()
        pos = bar.value()
        self.refresh_view()
        QTimer.singleShot(0, lambda: bar.setValue(pos))

    # ---------- "Show more" button ----------
    def _more_button(self, entry_id):
        is_open = entry_id in self.expanded
        b = QPushButton("Show less  ▴" if is_open else "Show more  ▾")
        b.setObjectName("MoreBtnOpen" if is_open else "MoreBtn")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self.toggle_details(entry_id))
        return b

    def toggle_details(self, entry_id):
        if entry_id in self.expanded:
            self.expanded.discard(entry_id)
        else:
            self.expanded.add(entry_id)
        self.last_entry_id = entry_id
        self._refresh_keep_scroll()

    # ---------- server table ----------
    def _server_table(self, servers, show_env=False, hit=None):
        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        head = QFrame()
        head.setObjectName("TableHead")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 9, 14, 9)
        hl.setSpacing(10)
        for key, title, width in COLS:
            if key == "env" and not show_env:
                continue
            lab = QLabel(title)
            if width:
                hl.addWidget(cell(lab, width))
            else:
                lab.setMinimumWidth(STRETCH_MIN)
                hl.addWidget(lab, 1)
        hl.addWidget(cell(QLabel(""), MORE_W))
        cl.addWidget(head)
        if not servers:
            e = QLabel("No servers here yet. Use “+ Add” → Server.")
            e.setObjectName("Empty")
            cl.addWidget(e)
        for s in servers:
            cl.addWidget(self._server_row(s, show_env, hit))
        fixed = sum(w for k, _, w in COLS if w and (show_env or k != "env")) + MORE_W
        n = sum(1 for k, _, _ in COLS if show_env or k != "env") + 1
        card.setMinimumWidth(fixed + 2 * STRETCH_MIN + (n - 1) * 10 + 30)
        return card

    def _server_row(self, s, show_env, hit):
        is_open = s["id"] in self.expanded
        wrap = ClickFrame()
        wrap.setObjectName("Row")
        wrap.setProperty("selected", "true" if is_open else "false")
        outer = QVBoxLayout(wrap)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        line = QWidget()
        lay = QHBoxLayout(line)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(10)
        nm = s["name"] or "(no name)"
        if show_env:
            lay.addWidget(cell(env_badge(s["env"]), 58))
        name = QLabel(nm)
        name.setObjectName("RowName")
        name.setWordWrap(True)
        name.setFixedWidth(150)
        lay.addWidget(name)
        ipcol = QWidget()
        ipcol.setFixedWidth(184)
        il = QVBoxLayout(ipcol)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(4)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(4)
        priv = CopyChip(self._ip(s["private_ip"], s["id"]), s["private_ip"], f"Private IP of {nm}",
                        "hit" if hit else "ip", mono=True)
        priv.setToolTip("Private IP - click to copy")
        top.addWidget(priv)
        if s["private_ip"] or s["public_ip"]:
            top.addWidget(self._eye_button(s["id"]))
        top.addStretch(1)
        il.addLayout(top)
        if s["public_ip"]:
            pub = CopyChip(f"pub  {self._ip(s['public_ip'], s['id'])}", s["public_ip"], f"Public IP of {nm}",
                           "plain", mono=True)
            pub.setToolTip("Public IP - click to copy")
            il.addWidget(pub, 0, Qt.AlignLeft)
        lay.addWidget(ipcol)
        logcol = QWidget()
        logcol.setFixedWidth(132)
        ll = QVBoxLayout(logcol)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(4)
        ll.addWidget(CopyChip(s["username"], s["username"], f"Username of {nm}", "plain"), 0, Qt.AlignLeft)
        ll.addWidget(CopyChip(MASK, s["password"], f"Password of {nm}", "pwd"), 0, Qt.AlignLeft)
        lay.addWidget(logcol)
        mods = [chip(m, bool(hit) and hit in m.lower()) for m in s["modules"]]
        mw = flow_widget(mods) if mods else QLabel("—")
        mw.setMinimumWidth(STRETCH_MIN)
        nw = bullets(s["notes"], "—")
        nw.setMinimumWidth(STRETCH_MIN)
        lay.addWidget(mw, 1)
        lay.addWidget(nw, 1)
        lay.addWidget(cell(self._more_button(s["id"]), MORE_W))
        lay.setAlignment(Qt.AlignTop)
        outer.addWidget(line)
        if is_open:
            outer.addWidget(self._server_details(s))
        wrap.rightClicked.connect(lambda pos, sid=s["id"]: self._context_menu(sid, pos))
        self.row_widgets[s["id"]] = wrap
        return wrap

    # ---------- inline details ----------
    def _section(self, title, count=None):
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        row = QHBoxLayout()
        t = QLabel(title)
        t.setObjectName("SectionTitle")
        row.addWidget(t)
        row.addStretch(1)
        if count is not None:
            c = QLabel(str(count))
            c.setObjectName("Muted")
            row.addWidget(c)
        v.addLayout(row)
        return box, v

    def _notes_section(self, notes):
        box, v = self._section("Notes", len(notes))
        nb = QFrame()
        nb.setObjectName("NotesBox")
        nl = QVBoxLayout(nb)
        nl.setContentsMargins(4, 4, 4, 4)
        nl.addWidget(bullets(notes, "No notes yet. Use Edit to add bullet-point notes."))
        v.addWidget(nb)
        v.addStretch(1)
        return box

    def _actions_row(self, e):
        row = QHBoxLayout()
        row.setSpacing(8)
        for text, obj, fn in (("Edit", "Primary", lambda: self.edit_entry(e["id"])),
                              (f"Duplicate to {'UAT' if e['env'] == 'Live' else 'Live'}", "Secondary",
                               lambda: self.duplicate(e["id"], "UAT" if e["env"] == "Live" else "Live")),
                              ("Password history", "Secondary", lambda: HistoryDialog(self, e).exec()),
                              ("Delete", "Danger", lambda: self.delete_entry(e["id"]))):
            b = QPushButton(text)
            b.setObjectName(obj)
            b.clicked.connect(fn)
            row.addWidget(b)
        info = QLabel(f"Password changed {e.get('password_changed', '-')} · edited {e.get('updated', '-')}")
        info.setObjectName("Hint")
        row.addSpacing(10)
        row.addWidget(info)
        row.addStretch(1)
        return row

    def _tile_flow(self, tiles, width=190):
        w = QWidget()
        fl = FlowLayout(w, 8, 8)
        for t in tiles:
            t.setFixedWidth(width)
            fl.addWidget(t)
        return w

    def _server_details(self, s):
        nm = s["name"] or "(no name)"
        box = QFrame()
        box.setObjectName("DetailBox")
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(14)
        tiles = [Tile(lab, disp, val, f"{lab} of {nm}", mono=mono) for lab, disp, val, mono in (
            ("Private IP", self._ip(s["private_ip"], s["id"]), s["private_ip"], True),
            ("Public IP", self._ip(s["public_ip"], s["id"]), s["public_ip"], True),
            ("SSH port", s["ssh_port"], s["ssh_port"], True),
            ("Username", s["username"], s["username"], False),
            ("Password", MASK, s["password"], False))]
        v.addWidget(self._tile_flow(tiles))
        cols = QHBoxLayout()
        cols.setSpacing(18)
        mbox, mv = self._section("Modules running", len(s["modules"]))
        ml = QFrame()
        ml.setObjectName("ModuleList")
        mll = QVBoxLayout(ml)
        mll.setContentsMargins(0, 0, 0, 0)
        mll.setSpacing(0)
        if not s["modules"]:
            x = QLabel("No modules listed.")
            x.setObjectName("ModuleItem")
            mll.addWidget(x)
        for i, m in enumerate(s["modules"], 1):
            x = QLabel(f"<span style='color:#16A34A'>●</span>&nbsp;&nbsp;{i}.&nbsp;&nbsp;{html_escape(m)}")
            x.setTextFormat(Qt.RichText)
            x.setObjectName("ModuleItem")
            x.setWordWrap(True)
            mll.addWidget(x)
        mv.addWidget(ml)
        mv.addStretch(1)
        cols.addWidget(mbox, 1)
        cols.addWidget(self._notes_section(s["notes"]), 1)
        apps = self.vault.apps_on_server(s["id"])
        abox, av = self._section("Apps on this server", len(apps))
        if apps:
            btns = []
            for a in apps:
                b = QPushButton(a["name"] or a["app_type"])
                b.setObjectName("ChipIp")
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _=False, aa=a: self.goto_entry(aa))
                btns.append(b)
            av.addWidget(flow_widget(btns))
        else:
            x = QLabel("No apps linked.")
            x.setObjectName("Muted")
            av.addWidget(x)
        av.addStretch(1)
        cols.addWidget(abox, 1)
        v.addLayout(cols)
        v.addLayout(self._actions_row(s))
        return box

    # ---------- app cards ----------
    def _app_grid(self, apps, hit=None):
        box = QWidget()
        lay = FlowLayout(box, 14, 14)
        if not apps:
            e = QLabel("No apps here yet. Use “+ Add” → App to save Keycloak, ArgoCD, Redis, ClickHouse and other logins.")
            e.setObjectName("Empty")
            e.setWordWrap(True)
            e.setFixedWidth(600)
            lay.addWidget(e)
        for a in apps:
            lay.addWidget(self._app_card(a, hit))
        return box

    def _app_card(self, a, hit=None):
        is_open = a["id"] in self.expanded
        card = ClickFrame()
        card.setObjectName("AppCard")
        card.setProperty("selected", "true" if is_open else "false")
        card.setFixedWidth(640 if is_open else 300)
        v = QVBoxLayout(card)
        v.setContentsMargins(14, 14, 14, 12)
        v.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(monogram(a["app_type"]))
        tv = QVBoxLayout()
        tv.setSpacing(0)
        n = QLabel(a["name"] or a["app_type"])
        n.setObjectName("AppName")
        n.setWordWrap(True)
        kind_label = APP_TYPE_INFO.get(a["app_type"], ("", "App"))[1]
        same = (a["name"] or "").strip().lower() == a["app_type"].lower() or a["app_type"] == "Other"
        t = QLabel((kind_label if same else f"{a['app_type']} · {kind_label}") + f"  ·  {a['env']}")
        t.setObjectName("Muted")
        tv.addWidget(n)
        tv.addWidget(t)
        top.addLayout(tv, 1)
        top.addWidget(badge("SSH" if a["ssh_enabled"] else "DIRECT", "BadgeSsh" if a["ssh_enabled"] else "BadgeDirect"), 0, Qt.AlignTop)
        v.addLayout(top)
        shown_host = self._ip(a["host"], a["id"], only_if_ip=True)
        addr = shown_host + (f":{a['port']}" if a["port"] and not a["host"].startswith("http") else "")
        url = CopyChip(addr, a["host"], f"Host of {a['name']}", "box", mono=True)
        url.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        hostrow = QHBoxLayout()
        hostrow.setSpacing(4)
        hostrow.addWidget(url, 1)
        if looks_like_ip(a["host"]) or (a["ssh_enabled"] and looks_like_ip(a["ssh_host"])):
            hostrow.addWidget(self._eye_button(a["id"]))
        v.addLayout(hostrow)
        r = QHBoxLayout()
        r.setSpacing(6)
        u = CopyChip(a["username"], a["username"], f"Username of {a['name']}", "pwd")
        p = CopyChip(MASK, a["password"], f"Password of {a['name']}", "pwd")
        for w in (u, p):
            w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            r.addWidget(w)
        v.addLayout(r)
        foot = QHBoxLayout()
        srv = self.vault.find(a.get("server_id")) if a.get("server_id") else None
        on = QLabel(f"Runs on <b>{html_escape(srv['name'])}</b>" if srv else "Not linked to a server")
        on.setObjectName("Muted")
        foot.addWidget(on, 1)
        foot.addWidget(self._more_button(a["id"]))
        v.addLayout(foot)
        if is_open:
            v.addWidget(self._app_details(a, srv))
        card.rightClicked.connect(lambda pos, aid=a["id"]: self._context_menu(aid, pos))
        self.row_widgets[a["id"]] = card
        return card

    def _app_details(self, a, srv):
        nm = a["name"] or a["app_type"]
        box = QFrame()
        box.setObjectName("DetailBox")
        v = QVBoxLayout(box)
        v.setContentsMargins(14, 12, 14, 14)
        v.setSpacing(12)
        caps = QLabel("APP LOGIN")
        caps.setObjectName("SmallCaps")
        v.addWidget(caps)
        tiles = [("Host / URL", self._ip(a["host"], a["id"], only_if_ip=True), a["host"], True),
                 ("Port", a["port"], a["port"], True),
                 ("Username", a["username"], a["username"], False), ("Password", MASK, a["password"], False)]
        if a["database"]:
            tiles.append(("Database / realm", a["database"], a["database"], False))
        g = QGridLayout()
        g.setSpacing(8)
        for i, (lab, disp, val, mono) in enumerate(tiles):
            t = Tile(lab, disp, val, f"{lab} of {nm}", mono=mono)
            if i == 0:
                g.addWidget(t, 0, 0, 1, 2)
            else:
                g.addWidget(t, 1 + (i - 1) // 2, (i - 1) % 2)
        v.addLayout(g)
        if a["ssh_enabled"]:
            sb = QFrame()
            sb.setObjectName("SshBox")
            bl = QVBoxLayout(sb)
            bl.setContentsMargins(12, 10, 12, 12)
            bl.setSpacing(8)
            st = QLabel("SSH DETAILS · needed to reach this app")
            st.setObjectName("SshTitle")
            bl.addWidget(st)
            sg = QGridLayout()
            sg.setSpacing(8)
            key = a["ssh_key_path"]
            sg.addWidget(Tile("SSH hostname / IP", self._ip(a["ssh_host"], a["id"], only_if_ip=True), a["ssh_host"],
                              f"SSH host of {nm}", mono=True, ssh=True), 0, 0, 1, 2)
            sg.addWidget(Tile("SSH port", a["ssh_port"], a["ssh_port"], f"SSH port of {nm}", mono=True, ssh=True), 1, 0)
            sg.addWidget(Tile("SSH username", a["ssh_username"], a["ssh_username"], f"SSH username of {nm}", ssh=True), 1, 1)
            sg.addWidget(Tile("SSH password", MASK, a["ssh_password"], f"SSH password of {nm}", ssh=True), 2, 0)
            sg.addWidget(Tile("Key file", os.path.basename(key.replace("\\", "/")) if key else "", key,
                              f"Key file path of {nm}", ssh=True), 2, 1)
            bl.addLayout(sg)
            v.addWidget(sb)
        else:
            d = QLabel("Direct access: no SSH details needed.")
            d.setObjectName("Hint")
            v.addWidget(d)
        if srv:
            b = QPushButton(f"Runs on {srv['name']}")
            b.setObjectName("ChipIp")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda: self.goto_entry(srv))
            v.addWidget(b, 0, Qt.AlignLeft)
        v.addWidget(self._notes_section(a["notes"]))
        acts = self._actions_row(a)
        v.addLayout(acts)
        return box

    # ---------- search ----------
    def _show_search(self, text):
        low = text.lower()
        active = self.active_project
        all_results = self.vault.search(text)
        results = [e for e in all_results if not active or e["project"] == active]
        elsewhere = len(all_results) - len(results)
        servers = [e for e in results if e["kind"] == "server"]
        apps = [e for e in results if e["kind"] == "app"]
        servers.sort(key=lambda e: (e["project"].lower(), ENVIRONMENTS.index(e["env"]) if e["env"] in ENVIRONMENTS else 9, e["name"].lower()))
        self.refresh_tree(matches={e["id"] for e in results})

        module_names = {}
        for s in servers:
            for m in s["modules"]:
                if low in m.lower():
                    module_names[m] = module_names.get(m, 0) + 1
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(14)

        banner = QFrame()
        banner.setObjectName("Banner")
        bl = QVBoxLayout(banner)
        bl.setContentsMargins(20, 16, 20, 16)
        bl.setSpacing(10)
        top = QHBoxLayout()
        tv = QVBoxLayout()
        tv.setSpacing(2)
        where = f" in {active}" if active else ""
        mod_servers = [s for s in servers if any(low in m.lower() for m in s["modules"])]
        if module_names:
            best = max(module_names, key=module_names.get)
            kicker = "MODULE FOUND" + (f" · {active.upper()}" if active else " · ALL PROJECTS")
            title = (f"{best} runs on {len(mod_servers)} server{'s' if len(mod_servers) != 1 else ''}{where}"
                     if len(module_names) == 1 else
                     f"“{text}” matches {len(module_names)} modules on {len(mod_servers)} servers{where}")
        else:
            kicker = "SEARCH RESULTS" + (f" · {active.upper()}" if active else " · ALL PROJECTS")
            title = (f"{len(servers)} server{'s' if len(servers) != 1 else ''} and {len(apps)} "
                     f"app{'s' if len(apps) != 1 else ''} match “{text}”{where}")
        k = QLabel(kicker)
        k.setObjectName("BannerKicker")
        t = QLabel(title)
        t.setObjectName("BannerTitle")
        t.setWordWrap(True)
        counts = {env: sum(1 for s in servers if s["env"] == env) for env in ENVIRONMENTS}
        projects = sorted({s["project"] for s in results})
        sub = QLabel(f"<span style='color:#9F1C1C;font-weight:600'>Live {counts.get('Live', 0)}</span>  ·  "
                     f"<span style='color:#1E40AF;font-weight:600'>UAT {counts.get('UAT', 0)}</span>  ·  "
                     f"{len(projects)} project{'s' if len(projects) != 1 else ''}"
                     + (f" ({html_escape(', '.join(projects[:4]))})" if projects else ""))
        sub.setTextFormat(Qt.RichText)
        sub.setObjectName("Muted")
        tv.addWidget(k)
        tv.addWidget(t)
        tv.addWidget(sub)
        top.addLayout(tv, 1)
        ips = [s["private_ip"] for s in servers if s["private_ip"]]
        if ips:
            copy_all = QPushButton(f"Copy all {len(ips)} private IPs")
            copy_all.setObjectName("Amber")
            copy_all.clicked.connect(lambda: self.copy("\n".join(ips), f"{len(ips)} private IPs"))
            top.addWidget(copy_all, 0, Qt.AlignTop)
            eye = self._eye_button(None, " Hide IPs" if self._is_revealed() else " Show IPs")
            top.addWidget(eye, 0, Qt.AlignTop)
        bl.addLayout(top)
        if servers:
            chips = []
            for s in servers:
                if not s["private_ip"]:
                    continue
                label = (f"{s['name']}  ·  {s['private_ip']}" if self._is_revealed(s["id"]) else s["name"] or "(no name)")
                c = CopyChip(f"{label}   {s['env'].upper()}", s["private_ip"],
                             f"Private IP of {s['name']}", "hit", mono=True)
                c.setToolTip(f"{s['project']} › {s['env']} › {s['name']}: click to copy its private IP")
                chips.append(c)
            bl.addWidget(flow_widget(chips, 8, 8))
        if active and elsewhere:
            row = QHBoxLayout()
            other = QLabel(f"{elsewhere} more match{'es' if elsewhere != 1 else ''} in other projects.")
            other.setObjectName("Muted")
            btn = QPushButton("Search all projects")
            btn.setObjectName("Link")
            btn.clicked.connect(lambda: self.set_active_project(None))
            row.addWidget(other)
            row.addWidget(btn)
            row.addStretch(1)
            bl.addLayout(row)
        lay.addWidget(banner)

        if servers:
            h = QLabel(f"Servers · {len(servers)}")
            h.setObjectName("SectionTitle")
            lay.addWidget(h)
            lay.addWidget(self._server_table(servers, show_env=True, hit=low))
        if apps:
            h = QLabel(f"Apps · {len(apps)}")
            h.setObjectName("SectionTitle")
            lay.addWidget(h)
            lay.addWidget(self._app_grid(apps, hit=low))
        if not results:
            e = QLabel(f"Nothing found{where}. Search looks in names, IPs, modules, apps, usernames and notes.")
            e.setObjectName("Empty")
            lay.addWidget(e)
        lay.addStretch(1)
        self.list_scroll.setWidget(page)
        self.status.setText("Matching private IPs are shown in amber. Press Esc to clear the search.")

    def goto_entry(self, e):
        self._clear_search_silently()
        self.filter = (e["project"], e["env"])
        self.kind = e["kind"]
        self.expanded.add(e["id"])
        self.last_entry_id = e["id"]
        self.refresh_all()
        w = self.row_widgets.get(e["id"])
        if w:
            QTimer.singleShot(50, lambda: self.list_scroll.ensureWidgetVisible(w))

    # ================= actions =================
    def _context_menu(self, entry_id, pos):
        e = self.vault.find(entry_id)
        if not e:
            return
        self.last_entry_id = entry_id
        m = QMenu(self)
        m.addAction("Hide details" if entry_id in self.expanded else "Show details",
                    lambda: self.toggle_details(entry_id))
        m.addAction("Edit…", lambda: self.edit_entry(entry_id))
        other = "UAT" if e["env"] == "Live" else "Live"
        m.addAction(f"Duplicate to {other}…", lambda: self.duplicate(entry_id, other))
        m.addAction("Password history…", lambda: HistoryDialog(self, e).exec())
        m.addSeparator()
        m.addAction("Delete", lambda: self.delete_entry(entry_id))
        m.exec(pos)

    def _projects(self):
        return self.vault.projects()

    def add_server(self):
        if not self.vault.is_unlocked:
            return
        e = blank_entry("server")
        e["project"], e["env"] = self.filter[0] or "", self.filter[1] or "Live"
        d = ServerDialog(self, e, self._projects())
        if d.exec() and d.result_data:
            new = self.vault.add(d.result_data)
            self._saved(new, "Server added.")

    def add_app(self):
        if not self.vault.is_unlocked:
            return
        e = blank_entry("app")
        e["project"], e["env"] = self.filter[0] or "", self.filter[1] or "Live"
        sel = self.vault.find(self.last_entry_id) if self.last_entry_id else None
        if sel and sel["kind"] == "server":
            e["server_id"] = sel["id"]
        d = AppDialog(self, e, self._projects(), self.vault.servers())
        if d.exec() and d.result_data:
            new = self.vault.add(d.result_data)
            self._saved(new, "App added.")

    def edit_entry(self, entry_id):
        e = self.vault.find(entry_id)
        if not e:
            return
        if e["kind"] == "server":
            d = ServerDialog(self, e, self._projects(), "Edit server")
        else:
            d = AppDialog(self, e, self._projects(), [s for s in self.vault.servers()], "Edit app")
        if d.exec() and d.result_data:
            self.vault.update(entry_id, d.result_data)
            self._saved(e, "Saved.")

    def duplicate(self, entry_id, env):
        e = self.vault.find(entry_id)
        copy = json.loads(json.dumps(e))
        copy["env"] = env
        copy["password"] = ""
        if copy["kind"] == "server":
            d = ServerDialog(self, copy, self._projects(), f"Duplicate to {env}")
        else:
            copy["ssh_password"] = ""
            d = AppDialog(self, copy, self._projects(), self.vault.servers(), f"Duplicate to {env}")
        if d.exec() and d.result_data:
            new = self.vault.add(d.result_data)
            self._saved(new, f"Copied to {env}.")

    def delete_entry(self, entry_id):
        e = self.vault.find(entry_id)
        if not e:
            return
        extra = ""
        if e["kind"] == "server":
            n = len(self.vault.apps_on_server(entry_id))
            if n:
                extra = f"\n\n{n} app(s) linked to this server will stay, but will no longer be linked."
        if QMessageBox.question(self, APP_NAME, f"Delete “{e['name']}” ({e['project']} / {e['env']})?{extra}") \
                == QMessageBox.Yes:
            self.vault.delete(entry_id)
            self.expanded.discard(entry_id)
            self._saved(None, "Deleted.")

    def _saved(self, entry, msg):
        try:
            self.vault.save()
        except Exception as ex:
            QMessageBox.critical(self, APP_NAME, f"Could not save the vault:\n{ex}")
            return
        if entry and not self.search.text().strip():
            self.filter = (entry["project"], entry["env"])
            self.kind = entry["kind"]
            self.last_entry_id = entry["id"]
        self.refresh_all()
        self.flash(msg)

    # ---------------- export / import ----------------
    def _counts(self, entries):
        counts = {}
        for e in entries:
            sv, ap = counts.get(e["project"], (0, 0))
            counts[e["project"]] = (sv + (e["kind"] == "server"), ap + (e["kind"] == "app"))
        return counts

    def export_projects(self, preselect=None):
        """Send projects to someone else (e.g. A → B). Needs B's receive code."""
        if not self.vault.is_unlocked:
            return
        if not self.vault.entries:
            QMessageBox.information(self, APP_NAME, "There is nothing to send yet.")
            return
        d = TransferExportDialog(self, self._counts(self.vault.entries), preselect, self.vault.verify_password)
        if not d.exec() or not d.result_data:
            return
        r = d.result_data
        entries = self.vault.select(r["projects"], r["envs"])
        if not entries:
            QMessageBox.information(self, APP_NAME, "No servers or apps match that selection.")
            return
        stamp = time.strftime("%Y-%m-%d-%H%M")
        name = r["projects"][0] if len(r["projects"]) == 1 else f"{len(r['projects'])}-projects"
        safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in name)
        default = os.path.join(os.path.expanduser("~"), f"HARPO-{safe}-{stamp}{TRANSFER_EXT}")
        path, _ = QFileDialog.getSaveFileName(self, "Save the transfer file", default,
                                              f"HARPO transfer (*{TRANSFER_EXT})")
        if not path:
            return
        if not path.lower().endswith(TRANSFER_EXT):
            path += TRANSFER_EXT
        meta = {"exported_at": time.strftime("%Y-%m-%d %H:%M"), "projects": r["projects"], "envs": r["envs"],
                "count": len(entries), "app_version": APP_VERSION,
                "exported_by": os.environ.get("USERNAME") or os.environ.get("USER", "")}
        try:
            words = export_for_code(entries, r["code"], path, meta)
        except (TransferError, OSError) as ex:
            QMessageBox.critical(self, APP_NAME, f"Could not create the transfer file:\n{ex}")
            return
        self.vault.log_event("sent", f"{', '.join(r['projects'])} ({'/'.join(r['envs'])}), {len(entries)} entries")
        self._safe_save()
        sv = sum(1 for e in entries if e["kind"] == "server")
        QMessageBox.information(
            self, APP_NAME,
            f"Transfer file created: {sv} servers and {len(entries) - sv} apps.\n\n{path}\n\n"
            f"Check words:  {words}\nThey must match the words on the receiver's screen.\n\n"
            "Send this file to the receiver now. Only their HARPO can open it, and only while their "
            "receive window is open (15 minutes at most). Even you cannot open this file.")

    def receive_transfer(self):
        """Receive projects from someone else: shows a one-time code, then imports the file."""
        if not self.vault.is_unlocked:
            return
        if self.receive_session is not None:
            self.receive_session.destroy("replaced")
        self.receive_session = ReceiveSession()
        d = ReceiveDialog(self, self.receive_session, self.copy)
        accepted = d.exec()
        session, self.receive_session = self.receive_session, None
        if not accepted or d.result_data is None:
            session.destroy("closed")              # closing the window destroys the key
            return
        entries, meta, path = d.result_data
        for e in entries:
            e["project"] = (e.get("project") or "Default").strip() or "Default"
        imported = self._choose_and_import(entries, meta, os.path.basename(path), warn_lost=True)
        removed = shred(path)
        self.vault.log_event("received", f"{', '.join(meta.get('projects', []))} from {meta.get('exported_by', '?')}"
                                         f"{'' if imported else ' (import cancelled)'}")
        self._safe_save()
        if imported:
            QMessageBox.information(self, APP_NAME, imported + ("\n\nThe transfer file was erased." if removed else
                                    "\n\nPlease delete the transfer file; it can never be opened again anyway."))

    def _choose_and_import(self, entries, meta, source_name, warn_lost=False):
        if not entries:
            QMessageBox.information(self, APP_NAME, "The file contains no servers or apps.")
            return None
        while True:
            d = ImportDialog(self, source_name, self._counts(entries), meta)
            if d.exec() and d.result_data:
                break
            if not warn_lost or QMessageBox.question(
                    self, APP_NAME, "Cancel the import?\n\nThis transfer can never be opened again, so the "
                                    "sender would have to make a new one for you.") == QMessageBox.Yes:
                return None
        chosen = [e for e in entries if e["project"] in d.result_data["projects"]]
        stats = self.vault.import_entries(chosen, d.result_data["mode"])
        self._saved(None, f"Imported {stats['added'] + stats['replaced']} entries.")
        return (f"Import finished.\n\nAdded: {stats['added']}\nReplaced: {stats['replaced']}\n"
                f"Skipped (already there): {stats['skipped']}")

    def merge_vault_file(self):
        """Brings in projects from another vault (or an old HARPO 3.2/3.3 backup export)."""
        if not self.vault.is_unlocked:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Merge another vault file", "",
                                              "HARPO vault or old backup (*.klv *.klexport);;All files (*)")
        if not path:
            return
        if os.path.abspath(path) == os.path.abspath(self.vault.path):
            QMessageBox.information(self, APP_NAME, "That is the vault you already have open.")
            return
        pwd, ok = QInputDialog.getText(self, APP_NAME, "Master password of that vault file:", QLineEdit.Password)
        if not ok:
            return
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                entries, meta = read_vault_file(path, pwd)
            finally:
                QApplication.restoreOverrideCursor()
        except VaultError as ex:
            QMessageBox.critical(self, APP_NAME, str(ex))
            return
        for e in entries:
            e["project"] = (e.get("project") or "Default").strip() or "Default"
        done = self._choose_and_import(entries, meta, os.path.basename(path))
        if done:
            self.vault.log_event("merged", os.path.basename(path))
            self._safe_save()
            QMessageBox.information(self, APP_NAME, done)

    def show_transfer_log(self):
        if self.vault.is_unlocked:
            TransferLogDialog(self, self.vault.meta.get("log", [])).exec()

    def _safe_save(self):
        try:
            self.vault.save()
        except Exception as ex:
            QMessageBox.critical(self, APP_NAME, f"Could not save the vault:\n{ex}")

    def save_copy(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save an encrypted copy of the vault",
                                              os.path.expanduser("~/servers-backup.klv"), "HARPO vault (*.klv)")
        if path:
            try:
                self.vault.save(path)
                self.flash("Encrypted copy saved.")
            except Exception as ex:
                QMessageBox.critical(self, APP_NAME, f"Could not save the copy:\n{ex}")

    def open_vault(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open a HARPO vault file", "", "HARPO vault (*.klv);;All files (*)")
        if path:
            self.set_vault_path(path)

    def change_master(self):
        d = ChangeMasterDialog(self)
        if d.exec() and d.value:
            try:
                self.vault.change_master_password(d.value)
                if self.quick.is_enabled(self.vault.path):
                    self.quick.disable(self.vault.path)
                    self.flash("Fingerprint / face unlock was switched off. Turn it on again from the File menu.")
                QMessageBox.information(self, APP_NAME, "Master password changed.")
            except VaultError as ex:
                QMessageBox.critical(self, APP_NAME, str(ex))

    def show_data_location(self):
        QMessageBox.information(self, APP_NAME,
                                f"Your encrypted vault file:\n{self.vault.path}\n\n"
                                "Back it up by copying this file (it stays encrypted). "
                                "Uninstalling HARPO does not delete it.")

    def about(self):
        QMessageBox.about(self, APP_NAME, f"<b>{APP_NAME} {APP_VERSION}</b><br><i>Named after Harpocrates, the Greek god of silence, "
                                          "secrecy and confidentiality.</i><br><br>Local, offline password locker for "
                                          "servers and apps.<br>AES-256-GCM encryption · scrypt key derivation.<br>"
                                          "Transfers: one-time X25519 receive keys, valid 15 minutes.<br>"
                                          "This app never connects to the internet.")

    def lock(self):
        if not self.vault.is_unlocked:
            return
        self._auto_quick_prompt = False
        self._locked_at = time.time()
        self._prompt_on_return = True            # used only when fingerprint / face is the default
        self._clear_clipboard(force=True)
        if self.receive_session is not None:
            self.receive_session.destroy("locked")
        self.vault.lock()
        self.revealed, self.reveal_all_until = {}, 0
        for w in QApplication.topLevelWidgets():
            if w is not self and w.isVisible() and w.isWindow() and hasattr(w, "reject"):
                w.reject()
        self.list_scroll.takeWidget()
        self.expanded = set()
        self.tree.clear()
        self.show_unlock()

    # ================= clipboard & feedback =================
    def copy(self, value, what):
        if not value:
            self.flash(f"{what}: empty")
            return
        QApplication.clipboard().setText(value)
        self._clip_value = value
        self._clip_timer.start(CLIPBOARD_CLEAR_SECONDS * 1000)
        self.status.setText(f"Copied {what}. The clipboard clears in {CLIPBOARD_CLEAR_SECONDS} seconds.")
        self.flash("✓ Copied", at_cursor=True)

    def _clear_clipboard(self, force=False):
        if self._clip_value is None:
            return
        cb = QApplication.clipboard()
        if force or cb.text() == self._clip_value:
            cb.clear()
            if self.vault.is_unlocked:
                self.status.setText("Clipboard cleared.")
        self._clip_value = None

    def flash(self, text, at_cursor=False):
        self.toast.setText(text)
        self.toast.adjustSize()
        if at_cursor:
            p = self.mapFromGlobal(QCursor.pos()) + QPoint(14, 12)
        else:
            p = QPoint(self.width() - self.toast.width() - 24, self.height() - self.toast.height() - 24)
        p.setX(max(0, min(p.x(), self.width() - self.toast.width() - 4)))
        p.setY(max(0, min(p.y(), self.height() - self.toast.height() - 4)))
        self.toast.move(p)
        self.toast.show()
        self.toast.raise_()
        self._toast_timer.start(1100 if at_cursor else 1800)

    @property
    def auto_lock_minutes(self):
        try:
            m = int(self.settings.get("auto_lock_minutes", AUTO_LOCK_DEFAULT_MIN))
        except (TypeError, ValueError):
            m = AUTO_LOCK_DEFAULT_MIN
        return max(AUTO_LOCK_MIN_MIN, min(AUTO_LOCK_MAX_MIN, m))   # never more than 16 hours

    def auto_lock_settings(self):
        if not self.vault.is_unlocked:
            return
        d = AutoLockDialog(self, self.auto_lock_minutes, AUTO_LOCK_MIN_MIN, AUTO_LOCK_MAX_MIN)
        if d.exec() and d.minutes:
            self.settings.set("auto_lock_minutes", d.minutes)
            self.last_activity = time.time()
            self._auto_lock_check()
            self.flash(f"Auto-lock set to {format_duration(d.minutes)}.")

    # ================= follow the computer's lock =================
    def showEvent(self, ev):
        super().showEvent(ev)
        self.os_lock.register_window(int(self.winId()))

    def nativeEvent(self, event_type, message):
        self.os_lock.handle_native(event_type, message)
        return False, 0           # only listening; Windows keeps handling the message normally

    def _follow_computer_lock(self):
        """Computer locked or woke from sleep -> lock HARPO. Computer unlocked again ->
        offer fingerprint / face at once (the person just signed in to the computer)."""
        slept = self.os_lock.slept()
        if self.os_lock.locked_event or slept:
            self.os_lock.locked_event = False
            if self.vault.is_unlocked:
                self.lock()
                self._locked_by_computer = True
        if self.os_lock.unlocked_event:
            self.os_lock.unlocked_event = False
            if getattr(self, "_locked_by_computer", False) and not self.vault.is_unlocked:
                self._locked_by_computer = False
                if self._can_quick_unlock():
                    self._auto_quick_prompt = True
                    self.show_unlock()

    def _auto_lock_check(self):
        self._follow_computer_lock()
        if self.vault.is_unlocked:
            limit = self.auto_lock_minutes * 60
            idle = time.time() - self.last_activity
            left = int(max(0, limit - idle))
            h, rem = divmod(left, 3600)
            m, sec = divmod(rem, 60)
            remaining = f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"
            self.side_foot.setText(f"Auto-lock in {remaining}  ·  change")
            if idle > limit:
                self.lock()
                return
            if self.revealed or self.reveal_all_until:
                self._expire_reveals()

    def closeEvent(self, ev):
        self.os_lock.unregister_window()
        self._clear_clipboard(force=True)
        if self.receive_session is not None:
            self.receive_session.destroy("closed")
        self.vault.lock()
        super().closeEvent(ev)
