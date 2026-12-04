"""Direction artistique : thème sombre, dégradés, accents lumineux."""
from __future__ import annotations

BG = "#0b0d12"
PANEL = "#12151d"
PANEL2 = "#171b26"
BORDER = "#232a3a"
TEXT = "#e9ecf5"
MUTED = "#8a93a8"
ACCENT = "#7c5cff"
ACCENT2 = "#00d4ff"
PINK = "#ff4fb8"
GREEN = "#2ee59d"
RED = "#ff4d5e"
ORANGE = "#ffb347"

CATEGORY_COLORS = {
    "AMOUR": "#ff4f8b",
    "FESTIF": "#ffb347",
    "FUN": "#2ee59d",
    "MAGIC": "#a78bfa",
    "GAMING": "#00d4ff",
    "CINÉMATIQUE": "#ff8a5c",
    "PERSONNALISÉ": "#c7d2fe",
}

QSS = f"""
* {{
    font-family: "Segoe UI Variable Display", "Segoe UI", "Inter", "Noto Sans", sans-serif;
    font-size: 13px;
    color: {TEXT};
}}
QMainWindow, QWidget#Root {{ background: {BG}; }}
QWidget#Sidebar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #10131b, stop:1 #0c0e14);
    border-right: 1px solid {BORDER};
}}
QLabel#Logo {{ font-size: 17px; font-weight: 800; letter-spacing: 2px; }}
QLabel#LogoSub {{ color: {MUTED}; font-size: 10px; letter-spacing: 3px; }}
QPushButton#Nav {{
    text-align: left; padding: 11px 16px; border: none; border-radius: 12px;
    background: transparent; color: {MUTED}; font-size: 13px; font-weight: 600;
}}
QPushButton#Nav:hover {{ background: #161a25; color: {TEXT}; }}
QPushButton#Nav:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(124,92,255,0.28), stop:1 rgba(0,212,255,0.10));
    color: white; border: 1px solid rgba(124,92,255,0.45);
}}
QFrame#Card {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 16px;
}}
QFrame#CardHi {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1a1630, stop:1 #101826);
    border: 1px solid rgba(124,92,255,0.5); border-radius: 16px;
}}
QLabel#H1 {{ font-size: 22px; font-weight: 800; }}
QLabel#H2 {{ font-size: 15px; font-weight: 700; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#Small {{ color: {MUTED}; font-size: 11px; }}
QLabel#Chip {{
    background: {PANEL2}; border: 1px solid {BORDER}; border-radius: 11px; padding: 3px 10px; font-size: 11px;
}}
QLabel#ChipOn {{
    background: rgba(46,229,157,0.12); border: 1px solid rgba(46,229,157,0.55); border-radius: 11px;
    padding: 3px 10px; font-size: 11px; color: {GREEN};
}}
QLabel#ChipRec {{
    background: rgba(255,77,94,0.16); border: 1px solid rgba(255,77,94,0.7); border-radius: 11px;
    padding: 3px 10px; font-size: 11px; color: {RED}; font-weight: 700;
}}
QLabel#ChipWarn {{
    background: rgba(255,179,71,0.12); border: 1px solid rgba(255,179,71,0.6); border-radius: 11px;
    padding: 3px 10px; font-size: 11px; color: {ORANGE};
}}
QPushButton {{
    background: {PANEL2}; border: 1px solid {BORDER}; border-radius: 10px; padding: 8px 14px; font-weight: 600;
}}
QPushButton:hover {{ border-color: {ACCENT}; background: #1c2131; }}
QPushButton:pressed {{ background: #232a3d; }}
QPushButton:disabled {{ color: #555c70; border-color: #1b202c; }}
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {ACCENT2});
    border: none; color: white;
}}
QPushButton#Primary:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8f73ff, stop:1 #33ddff); }}
QPushButton#Danger {{ background: rgba(255,77,94,0.15); border: 1px solid rgba(255,77,94,0.6); color: #ffb3bb; }}
QPushButton#Round {{
    border-radius: 26px; min-width: 52px; min-height: 52px; max-width: 52px; max-height: 52px; padding: 0;
    background: #1a1f2d;
}}
QPushButton#Round:checked {{ background: rgba(255,77,94,0.25); border: 1px solid {RED}; }}
QPushButton#Tag {{
    border-radius: 14px; padding: 6px 14px; background: {PANEL2}; color: {MUTED}; font-size: 12px;
}}
QPushButton#Tag:checked {{ background: rgba(124,92,255,0.25); border: 1px solid {ACCENT}; color: white; }}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
    background: #0f1219; border: 1px solid {BORDER}; border-radius: 9px; padding: 6px 10px; min-height: 18px;
    selection-background-color: {ACCENT};
}}
QComboBox:hover, QLineEdit:focus, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {PANEL}; border: 1px solid {BORDER}; selection-background-color: rgba(124,92,255,0.35); outline: 0;
}}
QSlider::groove:horizontal {{ height: 6px; background: #20263a; border-radius: 3px; }}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {ACCENT2}); border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: white; width: 16px; height: 16px; margin: -5px 0; border-radius: 8px; border: 2px solid {ACCENT};
}}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 36px; height: 20px; border-radius: 10px; background: #262d40; border: 1px solid {BORDER}; }}
QCheckBox::indicator:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {ACCENT2}); border: none;
}}
QCheckBox:disabled {{ color: #5b6275; }}
QCheckBox::indicator:disabled {{ background: #1a1f2c; border: 1px dashed #2a3146; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px; }}
QScrollBar::handle:vertical {{ background: #2a3146; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 4px; }}
QScrollBar::handle:horizontal {{ background: #2a3146; border-radius: 4px; min-width: 30px; }}
QTableWidget, QListWidget {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 12px; gridline-color: {BORDER};
    alternate-background-color: #141823;
}}
QTableWidget::item, QListWidget::item {{ padding: 4px; }}
QTableWidget::item:selected, QListWidget::item:selected {{ background: rgba(124,92,255,0.25); }}
QHeaderView::section {{
    background: {PANEL2}; border: none; border-bottom: 1px solid {BORDER}; padding: 8px; color: {MUTED}; font-weight: 700;
}}
QTabWidget::pane {{ border: none; }}
QToolTip {{ background: {PANEL2}; color: {TEXT}; border: 1px solid {BORDER}; padding: 6px; border-radius: 6px; }}
QProgressBar {{ background: #20263a; border: none; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {ACCENT2}); border-radius: 4px; }}
QMessageBox, QDialog {{ background: {PANEL}; }}
QMenu {{ background: {PANEL}; border: 1px solid {BORDER}; padding: 6px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: rgba(124,92,255,0.3); }}
"""
