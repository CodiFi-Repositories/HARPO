"""Colours and the Qt stylesheet (matches the approved HARPO v3 design)."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette, QColor

UI_FONT = "Segoe UI" if sys.platform == "win32" else (".AppleSystemUIFont" if sys.platform == "darwin" else "Inter")
MONO_FONTS = ["JetBrains Mono", "Cascadia Mono", "Consolas", "Menlo", "SF Mono", "DejaVu Sans Mono", "Courier New"]

ENV_COLORS = {"Live": ("#FDECEC", "#9F1C1C"), "UAT": ("#E0ECFF", "#1E40AF")}
TYPE_COLORS = {
    "Keycloak": ("#E0ECFF", "#1E40AF"), "ArgoCD": ("#FFEDD5", "#9A3412"), "Redis": ("#FDECEC", "#9F1C1C"),
    "ClickHouse": ("#FEF3C7", "#78350F"), "PostgreSQL": ("#E0F2FE", "#075985"), "MySQL": ("#E0F2F1", "#115E59"),
    "MongoDB": ("#DCFCE7", "#166534"), "Other": ("#EEF2F7", "#334155"),
}

QSS = f"""
* {{ font-family: "{UI_FONT}"; }}
QWidget {{ font-size: 13px; color: #0F172A; }}
QMainWindow, #Page, #Content {{ background: #F4F6F9; }}
QToolTip {{ background: #0F1B2D; color: white; border: 0; padding: 4px 8px; }}

/* ---------- menu bar (must not follow the system dark theme) ---------- */
QMenuBar {{ background: #F1F5F9; color: #0F172A; border-bottom: 1px solid #E2E8F0; }}
QMenuBar::item {{ background: transparent; color: #0F172A; padding: 4px 10px; }}
QMenuBar::item:selected {{ background: #E2E8F0; border-radius: 4px; }}
QMenuBar::item:disabled {{ color: #94A3B8; }}
QMenu::item:disabled {{ color: #94A3B8; }}
QListWidget {{ background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 8px; padding: 4px; }}
QListWidget::item {{ padding: 4px 2px; }}
QListWidget::item:selected {{ background: #DBEAFE; color: #0F172A; }}
QCheckBox, QRadioButton {{ color: #0F172A; spacing: 8px; }}
QSpinBox {{ background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 6px; padding: 4px 6px; }}
QMessageBox, QInputDialog {{ background: #FFFFFF; }}
QMessageBox QLabel {{ color: #0F172A; }}

/* ---------- top bar ---------- */
#TopBar {{ background: #0F1B2D; }}
#TopBar QLabel {{ color: #FFFFFF; }}
#AppTitle {{ font-size: 17px; font-weight: 700; }}
QLineEdit#Search {{ background: #1B2B44; border: 1px solid #2C4266; border-radius: 8px; color: #FFFFFF;
    padding: 0 12px; min-height: 38px; font-size: 14px; selection-background-color: #2563EB; }}
QLineEdit#Search[active="true"] {{ border: 2px solid #F59E0B; }}

/* ---------- buttons ---------- */
QPushButton {{ border-radius: 8px; padding: 8px 14px; font-weight: 600; }}
QPushButton#Primary {{ background: #2563EB; color: #FFFFFF; border: 0; }}
QPushButton#Primary:hover {{ background: #1D4ED8; }}
QPushButton#Primary:disabled {{ background: #CBD5E1; color: #F8FAFC; }}
QPushButton#Primary::menu-indicator {{ width: 0; }}
QPushButton#Ghost {{ background: transparent; color: #DCE6F5; border: 1px solid #2C4266; }}
QPushButton#Ghost:hover {{ background: #1B2B44; }}
QPushButton#Secondary {{ background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; }}
QPushButton#Secondary:hover {{ background: #F1F5F9; }}
QPushButton#DefaultOn {{ background: #DCFCE7; color: #166534; border: 1px solid #86EFAC; }}
QPushButton#DefaultOn:hover {{ background: #BBF7D0; }}
QPushButton#Biometric {{ background: #2563EB; color: #FFFFFF; border: 0; font-size: 15px; }}
QPushButton#Biometric:hover {{ background: #1D4ED8; }}
QPushButton#Secondary:disabled {{ color: #94A3B8; border-color: #E2E8F0; background: #F8FAFC; }}
QPushButton#Danger {{ background: #FFFFFF; color: #9F1C1C; border: 1px solid #FECACA; }}
QPushButton#Danger:hover {{ background: #FEF2F2; }}
QPushButton#DangerSolid {{ background: #B91C1C; color: #FFFFFF; border: 0; }}
QPushButton#DangerSolid:hover {{ background: #991B1B; }}
QPushButton#DangerSolid:disabled {{ background: #FCA5A5; color: #FFF5F5; }}
QPushButton#Amber {{ background: #B45309; color: #FFFFFF; border: 0; }}
QPushButton#Amber:hover {{ background: #92400E; }}
QPushButton#Link {{ background: transparent; border: 0; color: #1D4ED8; padding: 4px; font-weight: 500; }}
QPushButton#Link:hover {{ text-decoration: underline; }}

/* segmented control */
#Segment {{ background: #E2E8F0; border-radius: 8px; }}
#Segment QPushButton {{ background: transparent; border: 0; color: #334155; font-weight: 500; padding: 8px 18px; border-radius: 6px; }}
#Segment QPushButton:checked {{ background: #FFFFFF; color: #0F172A; font-weight: 700; }}
#SegmentSsh {{ background: #E2E8F0; border-radius: 8px; }}
#SegmentSsh QPushButton {{ min-width: 100px; background: transparent; border: 0; color: #334155; font-weight: 500; padding: 8px 18px; border-radius: 6px; }}
#SegmentSsh QPushButton:checked {{ background: #FFFFFF; color: #0F172A; font-weight: 700; }}

/* ---------- sidebar ---------- */
QTreeWidget#Sidebar {{ background: #13233A; border: 0; color: #C8D3E3; font-size: 14px; padding: 10px 6px; outline: 0; }}
QTreeWidget#Sidebar::item {{ padding: 7px 6px; }}

QTreeWidget#Sidebar::item:selected {{ background: #2563EB; color: #FFFFFF; }}
QPushButton#SidebarFoot {{ background: #13233A; color: #8FA3C0; font-size: 12px; font-weight: 500; padding: 12px 14px; border: 0; border-top: 1px solid #22385A; border-radius: 0; text-align: left; }}
QPushButton#SidebarFoot:hover {{ color: #FFFFFF; background: #1B3150; }}

/* ---------- cards, rows ---------- */
#Card {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; }}
#TableHead {{ background: #F8FAFC; border-bottom: 1px solid #E2E8F0; border-top-left-radius: 10px; border-top-right-radius: 10px; }}
#TableHead QLabel {{ color: #475569; font-size: 11px; font-weight: 700; }}
#Row {{ background: #FFFFFF; border-bottom: 1px solid #EEF2F7; }}
#Row:hover {{ background: #F8FAFC; }}
#Row[selected="true"] {{ background: #F8FBFF; border-left: 3px solid #2563EB; }}
#TableFoot {{ color: #475569; font-size: 12px; padding: 10px 14px; }}
#RowName {{ font-weight: 700; font-size: 14px; }}
#Muted {{ color: #475569; }}
#Crumb {{ color: #475569; font-size: 13px; }}
#PageTitle {{ font-size: 24px; font-weight: 700; }}
#SectionTitle {{ font-size: 13px; font-weight: 700; }}
#SmallCaps {{ font-size: 11px; font-weight: 700; color: #475569; }}

#AppCard {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; }}
#AppCard:hover {{ border: 1px solid #93C5FD; }}
#AppCard[selected="true"] {{ border: 2px solid #2563EB; }}
#AppName {{ font-size: 16px; font-weight: 700; }}

/* ---------- copy buttons ---------- */
QPushButton#ChipIp {{ background: #EEF4FF; color: #1E3A8A; border: 0; border-radius: 6px; padding: 5px 8px; font-weight: 500; text-align: left; }}
QPushButton#ChipIp:hover {{ background: #DBE7FF; }}
QPushButton#ChipHit {{ background: #FDE68A; color: #713F12; border: 2px solid #F59E0B; border-radius: 6px; padding: 4px 8px; font-weight: 700; text-align: left; }}
QPushButton#ChipHit:hover {{ background: #FCD34D; }}
QPushButton#ChipPlain {{ background: transparent; color: #334155; border: 0; padding: 5px 4px; font-weight: 500; text-align: left; }}
QPushButton#ChipPlain:hover {{ color: #1D4ED8; }}
QPushButton#ChipPwd {{ background: #FFFFFF; color: #0F172A; border: 1px solid #E2E8F0; border-radius: 6px; padding: 4px 8px; font-weight: 500; text-align: left; }}
QPushButton#ChipPwd:hover {{ border-color: #93C5FD; }}
QPushButton#ChipBox {{ background: #F8FAFC; color: #1E3A8A; border: 1px solid #E2E8F0; border-radius: 6px; padding: 6px 10px; font-weight: 500; text-align: left; }}
QPushButton#ChipBox:hover {{ border-color: #93C5FD; }}

QPushButton#Tile {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 8px 10px; text-align: left; }}
QPushButton#Tile:hover {{ border-color: #93C5FD; background: #F1F6FF; }}
QPushButton#TileSsh {{ background: #FFFFFF; border: 1px solid #DDD6FE; border-radius: 8px; padding: 8px 10px; text-align: left; }}
QPushButton#TileSsh:hover {{ border-color: #A78BFA; }}
#TileLabel {{ font-size: 11px; font-weight: 700; color: #475569; }}
#TileLabelSsh {{ font-size: 11px; font-weight: 700; color: #5B21B6; }}

/* ---------- tags, badges ---------- */
#ModChip {{ background: #EEF2F7; border: 1px solid #D9E1EC; color: #1E293B; border-radius: 10px; padding: 2px 8px; font-size: 12px; font-weight: 500; }}
#ModChipHit {{ background: #FDE68A; border: 1px solid #F59E0B; color: #713F12; border-radius: 10px; padding: 2px 9px; font-size: 12px; font-weight: 700; }}
#BadgeLive {{ background: #FDECEC; color: #9F1C1C; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 700; }}
#BadgeUAT {{ background: #E0ECFF; color: #1E40AF; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 700; }}
#BadgeOther {{ background: #EEF2F7; color: #334155; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 700; }}
#BadgeSsh {{ background: #EDE9FE; color: #5B21B6; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 700; }}
#BadgeDirect {{ background: #DCFCE7; color: #166534; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 700; }}

#NotesBox {{ background: #FFFBEB; border: 1px solid #FDE68A; border-radius: 8px; padding: 8px 10px; color: #3F2A06; }}
#ModuleList {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 8px; }}
#ModuleItem {{ border-bottom: 1px solid #EEF2F7; padding: 8px 12px; font-size: 14px; }}
#SshBox {{ background: #F5F3FF; border: 1px solid #DDD6FE; border-radius: 10px; }}
#SshTitle {{ color: #5B21B6; font-size: 12px; font-weight: 700; }}
#Banner {{ background: #FFFBEB; border: 1px solid #FCD34D; border-radius: 12px; }}
#BannerKicker {{ color: #78350F; font-size: 12px; font-weight: 700; }}
#BannerTitle {{ font-size: 22px; font-weight: 700; }}
#Empty {{ color: #475569; font-size: 14px; padding: 30px; }}

QPushButton#MoreBtn {{ background: #FFFFFF; color: #1D4ED8; border: 1px solid #BFD3FB; border-radius: 6px; padding: 5px 10px; font-weight: 600; }}
QPushButton#MoreBtn:hover {{ background: #EFF5FF; }}
QPushButton#MoreBtnOpen {{ background: #2563EB; color: #FFFFFF; border: 0; border-radius: 6px; padding: 6px 11px; font-weight: 600; }}
QPushButton#MoreBtnOpen:hover {{ background: #1D4ED8; }}
#DetailBox {{ background: #F8FAFC; border-top: 1px dashed #CBD5E1; }}
#AppCard #DetailBox {{ background: #FFFFFF; border: 0; border-top: 1px dashed #CBD5E1; }}
QPushButton#ScopePill {{ background: #FDE68A; color: #713F12; border: 0; border-radius: 15px; padding: 7px 14px; font-weight: 700; }}
QPushButton#ScopePill:hover {{ background: #FCD34D; }}
QPushButton#ScopePillOff {{ background: transparent; color: #9FB3CF; border: 1px solid #2C4266; border-radius: 15px; padding: 7px 14px; font-weight: 600; }}
#SidebarHint {{ background: #13233A; color: #8FA3C0; font-size: 11px; padding: 6px 14px; }}
QToolButton#EyeBtn {{ border: 0; border-radius: 6px; padding: 3px; background: transparent; }}
QToolButton#EyeBtn:hover {{ background: #E0ECFF; }}
QToolButton#EyeAll {{ border: 1px solid #BFD3FB; border-radius: 6px; padding: 4px 10px; color: #1D4ED8; font-weight: 600; background: #FFFFFF; }}
QToolButton#EyeAll:hover {{ background: #EFF5FF; }}
QScrollArea#BulletBox {{ background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; }}
#BulletInner {{ background: #FFFFFF; }}
#BulletDot {{ color: #2563EB; font-size: 16px; font-weight: 700; }}
QLineEdit#PointEdit {{ border: 0; border-bottom: 1px solid #EEF2F7; border-radius: 0; padding: 4px 2px; background: transparent; }}
QLineEdit#PointEdit:focus {{ border: 0; border-bottom: 2px solid #2563EB; }}
QPushButton#PointRemove {{ background: transparent; color: #94A3B8; border: 0; border-radius: 12px; padding: 0; font-size: 15px; font-weight: 600; }}
QPushButton#PointRemove:hover {{ background: #FEE2E2; color: #B91C1C; }}
QPushButton#AddPoint {{ background: #EFF5FF; color: #1D4ED8; border: 1px dashed #93C5FD; border-radius: 8px; padding: 6px 14px; font-weight: 600; }}
QPushButton#AddPoint:hover {{ background: #DBEAFE; }}
#Toast {{ background: #1E8449; color: #FFFFFF; border-radius: 6px; padding: 5px 10px; font-weight: 700; }}

/* ---------- unlock ---------- */
#UnlockCard {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 14px; }}
#UnlockTitle {{ font-size: 24px; font-weight: 700; }}
#Error {{ color: #B91C1C; }}

/* ---------- forms ---------- */
QLineEdit, QPlainTextEdit, QComboBox {{ background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 6px 10px; min-height: 24px; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 2px solid #2563EB; }}
QComboBox::drop-down {{ border: 0; width: 22px; }}
QComboBox QAbstractItemView {{ background: #FFFFFF; selection-background-color: #DBEAFE; selection-color: #0F172A; }}
QPushButton#TypeTile {{ background: #FFFFFF; border: 1px solid #CBD5E1; color: #334155; min-height: 30px; }}
QPushButton#TypeTile:checked {{ background: #EFF5FF; border: 2px solid #2563EB; color: #1E3A8A; }}
#FormLabel {{ font-weight: 600; }}
#Hint {{ color: #475569; font-size: 12px; }}
QDialog {{ background: #FFFFFF; }}
QScrollArea {{ border: 0; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QSplitter::handle {{ background: transparent; width: 14px; }}
QMenu {{ background: #FFFFFF; border: 1px solid #E2E8F0; padding: 4px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: #EFF5FF; color: #0F172A; }}
"""


LIGHT_PALETTE = {
    QPalette.Window: "#F4F6F9", QPalette.WindowText: "#0F172A", QPalette.Base: "#FFFFFF",
    QPalette.AlternateBase: "#F8FAFC", QPalette.Text: "#0F172A", QPalette.Button: "#FFFFFF",
    QPalette.ButtonText: "#0F172A", QPalette.BrightText: "#FFFFFF", QPalette.Highlight: "#2563EB",
    QPalette.HighlightedText: "#FFFFFF", QPalette.ToolTipBase: "#0F1B2D", QPalette.ToolTipText: "#FFFFFF",
    QPalette.PlaceholderText: "#64748B", QPalette.Link: "#1D4ED8", QPalette.Light: "#FFFFFF",
    QPalette.Midlight: "#E2E8F0", QPalette.Mid: "#CBD5E1", QPalette.Dark: "#94A3B8", QPalette.Shadow: "#475569",
}


def apply_theme(app):
    """HARPO always draws its own light theme. Without this, Windows / Mac dark mode mixed
    dark system colours with HARPO's light design (black lists, invisible File / Help)."""
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)     # Qt 6.8+
    except AttributeError:
        pass
    app.setStyle("Fusion")
    pal = QPalette()
    for group in (QPalette.Active, QPalette.Inactive):
        for role, color in LIGHT_PALETTE.items():
            pal.setColor(group, role, QColor(color))
    for role, color in LIGHT_PALETTE.items():
        pal.setColor(QPalette.Disabled, role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor("#94A3B8"))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
