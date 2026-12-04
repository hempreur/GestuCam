"""Direction artistique GCamtools : fond noir, néons cyan → violet, panneaux lumineux."""
from __future__ import annotations

BG = "#000000"
PANEL = "#0e0e10"
PANEL2 = "#16161a"
BORDER = "#2c2c36"
TEXT = "#eef3ff"
MUTED = "#a4a4b0"
ACCENT = "#7b5cff"  # violet
ACCENT2 = "#19c3ff"  # cyan
BLUE = "#2f7bff"
PINK = "#ff4fd8"
GREEN = "#2ee59d"
RED = "#ff3b5c"
ORANGE = "#ffb347"

FONT = '"Bahnschrift SemiBold SemiConden", "Bahnschrift", "Segoe UI Semibold", "Segoe UI", "Inter", "Noto Sans", sans-serif'

CATEGORY_COLORS = {
    "AMOUR": "#ff4f8b",
    "FESTIF": "#ffb347",
    "FUN": "#2ee59d",
    "MAGIC": "#a78bfa",
    "GAMING": "#19c3ff",
    "CINÉMATIQUE": "#ff8a5c",
    "PERSONNALISÉ": "#c7d2fe",
}

QSS = f"""
* {{
    font-family: {FONT};
    font-size: 14px;
    color: {TEXT};
}}
QMainWindow {{ background: {BG}; }}
QToolTip {{ background: {PANEL2}; color: {TEXT}; border: 1px solid {BORDER}; padding: 6px; border-radius: 6px; }}

/* ------------------------------------------------ navigation */
QPushButton#Nav {{
    text-align: left; padding: 0 18px; min-height: 52px; border: 1px solid transparent; border-radius: 14px;
    background: transparent; color: #c9d6f5; font-size: 17px;
}}
QPushButton#Nav:hover {{ background: rgba(47,123,255,0.12); color: white; }}
QPushButton#Nav:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #13a8ff, stop:0.55 #3b6bff, stop:1 #8a4dff);
    border: 1px solid #9fe3ff; color: white;
}}

/* ------------------------------------------------ textes */
QLabel#H1 {{ font-size: 26px; }}
QLabel#H2 {{ font-size: 19px; }}
QLabel#H3 {{ font-size: 16px; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#Small {{ color: {MUTED}; font-size: 12px; }}
QLabel#Tagline {{ color: #b9c2d8; font-size: 15px; letter-spacing: 1px; }}

/* ------------------------------------------------ cartes des écrans secondaires */
QFrame#Card, QFrame#CardHi {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(23,23,23,0.92), stop:1 rgba(14,14,14,0.92));
    border: 1px solid rgba(60,140,255,0.45); border-radius: 18px;
}}
QFrame#CardHi {{ border: 1px solid rgba(140,110,255,0.75); }}

/* ------------------------------------------------ boutons */
QPushButton {{
    background: rgba(31,31,31,0.85); border: 1px solid rgba(70,140,255,0.45); border-radius: 12px;
    padding: 8px 16px; font-size: 14px;
}}
QPushButton:hover {{ border-color: #7fd4ff; background: rgba(32,60,130,0.9); }}
QPushButton:pressed {{ background: rgba(40,80,170,0.95); }}
QPushButton:disabled {{ color: #5a6a90; border-color: #242424; }}
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #13a8ff, stop:0.55 #3b6bff, stop:1 #8a4dff);
    border: 1px solid #9fe3ff; color: white;
}}
QPushButton#Primary:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3cc0ff, stop:0.55 #5a84ff, stop:1 #a06bff); }}
QPushButton#Danger {{ background: rgba(255,59,92,0.15); border: 1px solid rgba(255,59,92,0.7); color: #ffc0cb; }}
QPushButton#Tag {{ border-radius: 14px; padding: 6px 14px; color: {MUTED}; font-size: 13px; }}
QPushButton#Tag:checked {{ background: rgba(47,123,255,0.35); border: 1px solid #7fd4ff; color: white; }}
QPushButton#Win {{
    min-width: 46px; max-width: 46px; min-height: 46px; max-height: 46px; padding: 0; border-radius: 12px;
    background: rgba(24,24,24,0.85); border: 1px solid rgba(90,150,255,0.45);
}}
QPushButton#WinClose {{
    min-width: 46px; max-width: 46px; min-height: 46px; max-height: 46px; padding: 0; border-radius: 12px;
    background: rgba(24,24,24,0.85); border: 1px solid rgba(255,80,140,0.6);
}}
QPushButton#WinClose:hover {{ background: rgba(255,59,92,0.55); }}
QPushButton#Gear {{
    min-width: 52px; max-width: 52px; min-height: 52px; max-height: 52px; padding: 0; border-radius: 14px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(120,80,255,0.45), stop:1 rgba(40,60,160,0.6));
    border: 1px solid #b08cff;
}}
QPushButton#CamPill {{
    text-align: left; padding: 6px 18px; border-radius: 20px; min-height: 52px;
    background: rgba(19,19,19,0.9); border: 1px solid rgba(80,170,255,0.55);
}}
QPushButton#Ghost {{ background: transparent; border: none; }}

/* ------------------------------------------------ champs */
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
    background: rgba(14,14,14,0.95); border: 1px solid rgba(70,140,255,0.45); border-radius: 10px;
    padding: 6px 10px; min-height: 18px; selection-background-color: {BLUE};
}}
QComboBox:hover, QLineEdit:focus {{ border-color: #7fd4ff; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {PANEL}; border: 1px solid {BORDER}; selection-background-color: rgba(47,123,255,0.45); outline: 0;
}}
QLineEdit#Search {{ border-radius: 18px; padding: 8px 14px 8px 36px; min-width: 230px; }}

QSlider::groove:horizontal {{ height: 6px; background: rgba(60,80,140,0.55); border-radius: 3px; }}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563ff, stop:1 #1ad1ff); border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: white; width: 18px; height: 18px; margin: -6px 0; border-radius: 9px; border: 3px solid #1a9cff;
}}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 38px; height: 20px; border-radius: 10px; background: #242424; border: 1px solid {BORDER}; }}
QCheckBox::indicator:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563ff, stop:1 #1ad1ff); border: none;
}}
QCheckBox:disabled {{ color: #5a6a90; }}
QCheckBox::indicator:disabled {{ background: #161616; border: 1px dashed #2c2c2c; }}

QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px; }}
QScrollBar::handle:vertical {{ background: rgba(80,120,220,0.5); border-radius: 4px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: rgba(80,120,220,0.5); border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QTableWidget, QListWidget {{
    background: rgba(14,14,14,0.85); border: 1px solid rgba(60,140,255,0.4); border-radius: 14px;
    gridline-color: rgba(60,100,200,0.25); alternate-background-color: rgba(26,26,26,0.6);
}}
QTableWidget::item:selected, QListWidget::item:selected {{ background: rgba(47,123,255,0.35); }}
QHeaderView::section {{
    background: rgba(24,24,24,0.95); border: none; border-bottom: 1px solid {BORDER}; padding: 8px; color: {MUTED};
}}
QProgressBar {{ background: #242424; border: none; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563ff, stop:1 #1ad1ff); border-radius: 4px; }}
QMessageBox, QDialog, QProgressDialog, QInputDialog, QColorDialog, QFileDialog {{ background: {PANEL}; }}
QMenu {{ background: {PANEL}; border: 1px solid {BORDER}; padding: 6px; }}
QMenu::item {{ padding: 8px 20px; border-radius: 6px; }}
QMenu::item:selected {{ background: rgba(47,123,255,0.4); }}
"""
