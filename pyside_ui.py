"""
PySide6 user interface for ChessBot.
"""

import json
import os
import sys
import time
from typing import Optional, Tuple

import config
from core import ChessBot
from screen_capture import select_region_interactive

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


ACCENT = "#e3ae62"
ACCENT_LIGHT = "#f0c47d"
BG = "#080d12"
PANEL = "rgba(22, 28, 34, 0.72)"
BORDER = "rgba(255, 255, 255, 0.10)"
TEXT = "#f5f7fb"
MUTED = "#aeb4bf"


def app_root() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def asset_path(name: str) -> str:
    return os.path.join(app_root(), "assets", name)


def trimmed_pixmap(name: str) -> QPixmap:
    path = asset_path(name)
    try:
        from PIL import Image
        from PIL.ImageQt import ImageQt

        image = Image.open(path).convert("RGBA")
        bbox = image.getchannel("A").getbbox()
        if bbox:
            image = image.crop(bbox)
        return QPixmap.fromImage(ImageQt(image))
    except Exception:
        return QPixmap(path)


def normalized_icon_pixmap(name: str, canvas_size: int = 28, glyph_size: int = 24) -> QPixmap:
    path = asset_path(name)
    try:
        from PIL import Image
        from PIL.ImageQt import ImageQt

        image = Image.open(path).convert("RGBA")
        bbox = image.getchannel("A").getbbox()
        if bbox:
            image = image.crop(bbox)
        image.thumbnail((glyph_size, glyph_size), Image.LANCZOS)
        canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
        canvas.paste(image, ((canvas_size - image.width) // 2, (canvas_size - image.height) // 2), image)
        return QPixmap.fromImage(ImageQt(canvas))
    except Exception:
        return QPixmap(path)


def add_shadow(widget: QWidget, blur: int = 26, y: int = 12, alpha: int = 90):
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, y)
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()


class SegmentedNumberControl(QWidget):
    value_changed = Signal(int)

    def __init__(self, labels=("1", "2", "3")):
        super().__init__()
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.buttons = []

        for index, label in enumerate(labels, 1):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setFixedSize(36, 34)
            button.setStyleSheet(
                """
                QPushButton {
                    color: #d8dde5;
                    background: rgba(255,255,255,0.05);
                    border: 1px solid rgba(255,255,255,0.10);
                    border-radius: 8px;
                    font: 700 15px "Roboto";
                }
                QPushButton:checked {
                    color: #101820;
                    background: #e3ae62;
                    border-color: #f0c47d;
                }
                QPushButton:hover {
                    border-color: rgba(227,174,98,0.55);
                }
                """
            )
            self.group.addButton(button, index)
            self.buttons.append(button)
            layout.addWidget(button)

        self.group.idClicked.connect(self.value_changed.emit)
        self.setValue(1)

    def value(self) -> int:
        checked = self.group.checkedId()
        return checked if checked > 0 else 1

    def setValue(self, value: int):
        value = max(1, min(3, int(value)))
        button = self.group.button(value)
        if button:
            button.setChecked(True)


class SegmentedChoiceControl(QWidget):
    value_changed = Signal(str)

    def __init__(self, choices):
        super().__init__()
        self.choices = choices
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        for index, (value, label) in enumerate(choices):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setMinimumSize(74, 34)
            button.setStyleSheet(
                """
                QPushButton {
                    color: #d8dde5;
                    background: rgba(255,255,255,0.05);
                    border: 1px solid rgba(255,255,255,0.10);
                    border-radius: 8px;
                    padding: 0 10px;
                    font: 700 14px "Roboto";
                }
                QPushButton:checked {
                    color: #101820;
                    background: #e3ae62;
                    border-color: #f0c47d;
                }
                QPushButton:hover {
                    border-color: rgba(227,174,98,0.55);
                }
                """
            )
            self.group.addButton(button, index)
            layout.addWidget(button)

        self.group.idClicked.connect(self._emit_value)
        self.setValue(choices[0][0])

    def value(self) -> str:
        checked = self.group.checkedId()
        if checked < 0:
            return self.choices[0][0]
        return self.choices[checked][0]

    def setValue(self, value: str):
        for index, (candidate, _) in enumerate(self.choices):
            if candidate == value:
                button = self.group.button(index)
                if button:
                    button.setChecked(True)
                return
        self.group.button(0).setChecked(True)

    def _emit_value(self, index: int):
        if 0 <= index < len(self.choices):
            self.value_changed.emit(self.choices[index][0])


class MoveArrowOverlay(QWidget):
    def __init__(self):
        super().__init__(None)
        self.move_uci = ""
        self.board_is_flipped = False
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput
            | Qt.NoDropShadowWindowHint
        )
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide)

    def show_move(
        self,
        move_uci: Optional[str],
        board_region: Optional[Tuple[int, int, int, int]],
        board_is_flipped: bool = False,
        duration_ms: int = 7000,
    ):
        if not move_uci or len(move_uci) < 4 or not board_region:
            self.hide()
            return

        x, y, width, height = [int(value) for value in board_region]
        if width <= 0 or height <= 0:
            self.hide()
            return

        self.move_uci = move_uci[:4].lower()
        self.board_is_flipped = board_is_flipped
        x, y, side = self._square_geometry(x, y, width, height)
        self.setGeometry(x, y, side, side)
        self.show()
        self.raise_()
        self.update()
        self.hide_timer.start(duration_ms)

    def paintEvent(self, event):
        if len(self.move_uci) < 4:
            return

        start = self._square_center(self.move_uci[:2])
        end = self._square_center(self.move_uci[2:4])
        if start is None or end is None:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        side = min(self.width(), self.height())
        width = max(3, side // 58)
        glow = QPen(QColor(14, 20, 28, 145), width + 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(glow)
        painter.drawLine(start, end)

        pen = QPen(QColor(74, 222, 128, 225), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(start, end)

    @staticmethod
    def _square_geometry(x: int, y: int, width: int, height: int) -> Tuple[int, int, int]:
        side = max(1, min(width, height))
        return x + (width - side) // 2, y + (height - side) // 2, side

    def _square_center(self, square: str) -> Optional[QPointF]:
        if len(square) != 2 or square[0] < "a" or square[0] > "h" or square[1] < "1" or square[1] > "8":
            return None

        file_index = ord(square[0]) - ord("a")
        rank = int(square[1])
        if self.board_is_flipped:
            col = 7 - file_index
            row = rank - 1
        else:
            col = file_index
            row = 8 - rank

        cell_w = self.width() / 8.0
        cell_h = self.height() / 8.0
        return QPointF((col + 0.5) * cell_w, (row + 0.5) * cell_h)

class AnalysisWorker(QThread):
    result_ready = Signal(object)
    status_changed = Signal(str, str)
    finished_cleanly = Signal()

    def __init__(self, settings: dict, region: Tuple[int, int, int, int], assume_board_region: bool):
        super().__init__()
        self.settings = settings.copy()
        self.region = region
        self.assume_board_region = assume_board_region
        self._stop = False
        self.bot: Optional[ChessBot] = None

    def run(self):
        try:
            self.bot = ChessBot(
                region=self.region,
                auto_update=self.settings["auto_update"],
                update_interval=self.settings["update_interval"],
                show_overlay=self.settings["overlay_enabled"],
                assume_board_region=self.assume_board_region,
                player_side=self.settings.get("player_side", "auto"),
            )

            if self.settings["auto_update"]:
                self.status_changed.emit("Авто-анализ запущен", "#4ade80")
                while not self._stop:
                    self._capture_once()
                    remaining = float(self.settings["update_interval"])
                    while remaining > 0 and not self._stop:
                        step = min(0.1, remaining)
                        time.sleep(step)
                        remaining -= step
            else:
                self.status_changed.emit("Анализируем позицию...", "#4ade80")
                while not self._stop:
                    if self._capture_once():
                        break
                    time.sleep(0.6)

        except Exception as exc:
            self.status_changed.emit(f"Ошибка запуска: {exc}", "#ef4444")
            self.result_ready.emit(None)
        finally:
            if self.bot:
                self.bot.close()
                self.bot = None
            self.finished_cleanly.emit()

    def stop(self):
        self._stop = True
        if self.bot:
            self.bot.stop()

    def _capture_once(self) -> bool:
        if self.bot is None:
            return False

        result = self.bot.capture_and_analyze()
        if result:
            self.result_ready.emit(result)
            return True

        code = self.bot.last_error_code
        if code == "invalid_fen":
            self.status_changed.emit("Распознан неполный FEN, сканирую ещё раз...", "#f0c47d")
        elif code == "recognition_failed":
            self.status_changed.emit("Доска не распознана, жду следующий кадр...", "#f0c47d")
        elif code == "capture_failed":
            self.status_changed.emit("Не удалось снять экран, пробую ещё раз...", "#f0c47d")
        elif code == "no_region":
            self.status_changed.emit("Область доски не выбрана", "#ef4444")
            self.result_ready.emit(None)
            self._stop = True
        else:
            message = self.bot.last_error_message or "Не удалось проанализировать позицию"
            self.status_changed.emit(message, "#ef4444")
        return False


class Shell(QWidget):
    def __init__(self):
        super().__init__()
        self.background = QPixmap(asset_path("chess_background.png"))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(BG))

        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0.0, QColor("#111820"))
        gradient.setColorAt(0.45, QColor("#090f15"))
        gradient.setColorAt(1.0, QColor("#05080c"))
        painter.fillRect(self.rect(), gradient)

        if not self.background.isNull():
            target_h = self.height()
            scaled = self.background.scaledToHeight(target_h, Qt.SmoothTransformation)
            x = self.width() - scaled.width()
            painter.setOpacity(0.92)
            painter.drawPixmap(x, 0, scaled)
            painter.setOpacity(1.0)

        veil = QLinearGradient(self.width() * 0.45, 0, self.width(), 0)
        veil.setColorAt(0.0, QColor(8, 13, 18, 235))
        veil.setColorAt(0.45, QColor(8, 13, 18, 116))
        veil.setColorAt(1.0, QColor(8, 13, 18, 24))
        painter.fillRect(self.rect(), veil)

        super().paintEvent(event)


class NavButton(QPushButton):
    def __init__(self, text: str, icon_name: str):
        super().__init__(text)
        self.setIcon(QIcon(normalized_icon_pixmap(icon_name)))
        self.setIconSize(QSize(28, 28))
        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(True)
        self.setFixedHeight(58)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet(
            """
            QPushButton {
                color: #cfd4dc;
                background: transparent;
                border: none;
                border-radius: 10px;
                padding: 0 14px;
                text-align: left;
                font: 16px "Roboto";
            }
            QPushButton:checked {
                color: #f1c47b;
                background: rgba(255, 255, 255, 0.08);
                border-left: 3px solid #f1c47b;
                font-weight: 700;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.06);
            }
            """
        )


class Sidebar(QFrame):
    navigate = Signal(str)

    def __init__(self):
        super().__init__()
        self.setFixedWidth(263)
        self.buttons = {}
        self.setObjectName("Sidebar")
        self.setStyleSheet(
            """
            #Sidebar {
                background: rgba(13, 19, 26, 0.78);
                border-right: 1px solid rgba(255, 255, 255, 0.11);
            }
            QLabel {
                color: white;
                background: transparent;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 44, 16, 22)
        layout.setSpacing(14)

        brand = QHBoxLayout()
        brand.setSpacing(12)
        brand.setAlignment(Qt.AlignVCenter)
        logo = QLabel()
        logo.setFixedSize(58, 58)
        logo.setAlignment(Qt.AlignCenter)
        logo.setPixmap(trimmed_pixmap("icon_logo.png").scaled(52, 52, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        brand.addWidget(logo)

        title = QLabel("<b>Chess</b><br><span style='color:#e6b76d;font-weight:700;'>Assistant</span>")
        title.setTextFormat(Qt.RichText)
        title.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        title.setStyleSheet('font: 25px "Roboto"; line-height: 105%;')
        brand.addWidget(title)
        brand.addStretch()
        layout.addLayout(brand)
        layout.addSpacing(34)

        items = [
            ("home", "Главная", "icon_home.png"),
            ("learning", "Обучение", "icon_book.png"),
            ("stats", "Статистика", "icon_stats.png"),
            ("tasks", "Задачи и тактики", "icon_puzzle.png"),
            ("analysis", "Анализ позиции", "icon_analysis.png"),
        ]

        for key, text, icon in items:
            button = NavButton(text, icon)
            button.clicked.connect(lambda checked=False, page=key: self.navigate.emit(page))
            self.buttons[key] = button
            layout.addWidget(button)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("background: rgba(255,255,255,0.12); max-height: 1px;")
        layout.addSpacing(18)
        layout.addWidget(line)
        layout.addSpacing(10)

        settings = NavButton("Настройки", "icon_settings.png")
        settings.clicked.connect(lambda: self.navigate.emit("settings"))
        self.buttons["settings"] = settings
        layout.addWidget(settings)
        layout.addStretch()

        profile = QFrame()
        profile.setObjectName("Profile")
        profile.setFixedHeight(108)
        profile.setStyleSheet(
            """
            #Profile {
                background: rgba(255,255,255,0.04);
                border: 1px solid rgba(255,255,255,0.08);
                border-radius: 12px;
            }
            """
        )
        prow = QHBoxLayout(profile)
        prow.setContentsMargins(18, 14, 16, 14)
        badge = QLabel()
        badge.setFixedSize(40, 40)
        badge.setStyleSheet("border-radius:20px;background:#e3ae62;")
        badge.setPixmap(QPixmap(asset_path("icon_user.png")).scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        prow.addWidget(badge)
        ptext = QLabel("<b>Гость</b><br><span style='color:#b8bec8;font-size:13px;'>Войдите, чтобы<br>сохранить прогресс</span>")
        ptext.setTextFormat(Qt.RichText)
        ptext.setStyleSheet('font: 15px "Roboto";')
        prow.addWidget(ptext)
        prow.addStretch()
        arrow = QLabel("›")
        arrow.setStyleSheet("color:#d8dde5;font-size:34px;")
        prow.addWidget(arrow)
        layout.addWidget(profile)

    def set_active(self, page: str):
        for key, button in self.buttons.items():
            button.setChecked(key == page)


class FeatureCard(QFrame):
    clicked = Signal(str)

    def __init__(self, key: str, title: str, body: str, icon_name: str):
        super().__init__()
        self.key = key
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(198, 260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setObjectName("FeatureCard")
        self.setStyleSheet(
            """
            #FeatureCard {
                background: rgba(18, 24, 31, 0.58);
                border: 1px solid rgba(255,255,255,0.11);
                border-radius: 10px;
            }
            #FeatureCard:hover {
                border: 1px solid rgba(227,174,98,0.46);
                background: rgba(24, 31, 39, 0.72);
            }
            QLabel { background: transparent; }
            """
        )
        add_shadow(self, 22, 8, 54)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 20, 18, 18)
        layout.setSpacing(10)

        icon_wrap = QFrame()
        icon_wrap.setFixedSize(104, 104)
        icon_wrap.setStyleSheet(
            "background: rgba(255,255,255,0.045); border: 1px solid rgba(255,255,255,0.08); border-radius: 10px;"
        )
        iw = QVBoxLayout(icon_wrap)
        iw.setContentsMargins(0, 0, 0, 0)
        icon = QLabel()
        icon.setAlignment(Qt.AlignCenter)
        icon.setPixmap(QPixmap(asset_path(icon_name)).scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        iw.addWidget(icon)
        layout.addWidget(icon_wrap, alignment=Qt.AlignHCenter)
        layout.addSpacing(6)

        title_label = QLabel(title)
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setWordWrap(True)
        title_label.setStyleSheet(f'color:{TEXT}; font: 700 19px "Roboto";')
        layout.addWidget(title_label)

        body_label = QLabel(body)
        body_label.setAlignment(Qt.AlignCenter)
        body_label.setWordWrap(True)
        body_label.setStyleSheet(f'color:{MUTED}; font: 15px "Roboto"; line-height: 145%;')
        layout.addWidget(body_label)
        layout.addStretch()

        arrow = QLabel("→")
        arrow.setAlignment(Qt.AlignCenter)
        arrow.setStyleSheet("color:#aeb4bf;font-size:22px;")
        layout.addWidget(arrow)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.key)
        super().mouseReleaseEvent(event)


class QuickAction(QPushButton):
    def __init__(self, title: str, subtitle: str, icon_name: str, primary: bool = False):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(118)
        self.setIcon(QIcon(asset_path(icon_name)))
        self.setIconSize(QSize(42, 42))
        self.setText(f"{title}\n{subtitle}")
        if primary:
            self.setStyleSheet(
                """
                QPushButton {
                    color: #101820;
                    background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #f0c47d, stop:1 #c9964d);
                    border: 1px solid rgba(255,255,255,0.15);
                    border-radius: 10px;
                    padding: 18px 26px;
                    text-align: left;
                    font: 17px "Roboto";
                    font-weight: 600;
                }
                QPushButton:hover { background: #f1c982; }
                """
            )
        else:
            self.setStyleSheet(
                """
                QPushButton {
                    color: #f1c47b;
                    background: rgba(12, 18, 25, 0.74);
                    border: 1px solid #c9964d;
                    border-radius: 10px;
                    padding: 18px 26px;
                    text-align: left;
                    font: 17px "Roboto";
                    font-weight: 600;
                }
                QPushButton:hover { background: rgba(28, 35, 43, 0.90); }
                """
            )


class HomePage(QWidget):
    start_requested = Signal()
    analysis_requested = Signal()
    feature_requested = Signal(str)

    def __init__(self):
        super().__init__()
        self.recent_layout = None
        self.setStyleSheet("background: transparent;")
        root = QVBoxLayout(self)
        root.setContentsMargins(56, 92, 300, 38)
        root.setSpacing(24)

        title = QLabel("Добро пожаловать!")
        title.setStyleSheet(f'color:{TEXT}; font: 800 41px "Roboto";')
        root.addWidget(title)

        subtitle = QLabel("Ваш помощник в мире шахмат")
        subtitle.setStyleSheet(f'color:{ACCENT_LIGHT}; font: 700 34px "Roboto";')
        root.addWidget(subtitle)

        intro = QLabel("Анализируйте позиции, находите лучшие ходы<br>и улучшайте свою игру.")
        intro.setTextFormat(Qt.RichText)
        intro.setStyleSheet(f'color:{MUTED}; font: 19px "Roboto"; line-height: 150%;')
        root.addWidget(intro)
        root.addSpacing(18)

        cards = QGridLayout()
        cards.setHorizontalSpacing(18)
        cards.setVerticalSpacing(16)
        features = [
            ("learning", "Обучение", "Изучайте шахматные\nтактики, дебюты\nи эндшпили.", "icon_book.png"),
            ("stats", "Статистика", "Отслеживайте свой\nпрогресс и улучшайте\nнавыки.", "icon_stats.png"),
            ("tasks", "Задачи и тактики", "Решайте шахматные\nзадачи и развивайте\nмышление.", "icon_puzzle.png"),
            ("analysis", "Анализ позиций", "Оценивайте позиции\nи находите лучшие\nходы.", "icon_analysis.png"),
        ]
        for index, (key, head, body, icon) in enumerate(features):
            card = FeatureCard(key, head, body, icon)
            card.clicked.connect(self.feature_requested.emit)
            cards.addWidget(card, 0, index)
            cards.setColumnStretch(index, 1)
        root.addLayout(cards)

        quick_title = QLabel("Быстрый старт")
        quick_title.setStyleSheet(f'color:{TEXT}; font: 700 22px "Roboto";')
        root.addWidget(quick_title)

        quick = QHBoxLayout()
        quick.setSpacing(22)
        new_game = QuickAction("Новая партия", "Начать игру с анализом", "icon_board.png", True)
        new_game.clicked.connect(self.start_requested.emit)
        quick.addWidget(new_game, 3)
        analyze = QuickAction("Анализ позиции", "Загрузите позицию\nили введите FEN", "icon_trend.png", False)
        analyze.clicked.connect(self.analysis_requested.emit)
        quick.addWidget(analyze, 3)
        quick.addStretch(1)
        root.addLayout(quick)

        recent = QFrame()
        recent.setObjectName("Recent")
        recent.setMinimumHeight(132)
        recent.setStyleSheet(
            """
            #Recent {
                background: rgba(22,28,34,0.72);
                border: 1px solid rgba(255,255,255,0.10);
                border-radius: 14px;
            }
            QLabel { background: transparent; }
            """
        )
        add_shadow(recent, 28, 12, 80)
        recent_row = QHBoxLayout(recent)
        recent_row.setContentsMargins(28, 22, 28, 22)
        clock = QLabel("◷")
        clock.setStyleSheet(f"color:{MUTED};font-size:23px;")
        recent_row.addWidget(clock, alignment=Qt.AlignTop)
        self.recent_layout = QVBoxLayout()
        self.recent_layout.setSpacing(6)
        recent_row.addLayout(self.recent_layout, 1)
        open_all = QPushButton("Открыть все")
        open_all.setCursor(Qt.PointingHandCursor)
        open_all.setFixedSize(132, 48)
        open_all.setStyleSheet(
            """
            QPushButton {
                color: #c8ced7;
                background: rgba(255,255,255,0.04);
                border: 1px solid rgba(255,255,255,0.09);
                border-radius: 10px;
                font: 15px "Roboto";
            }
            QPushButton:hover { border-color: rgba(227,174,98,0.45); }
            """
        )
        recent_row.addWidget(open_all, alignment=Qt.AlignVCenter)
        root.addWidget(recent)
        root.addStretch()
        self.update_recent([])

    def update_recent(self, items):
        if self.recent_layout is None:
            return
        clear_layout(self.recent_layout)
        title = QLabel("Недавние анализы")
        title.setStyleSheet(f'color:{TEXT}; font: 700 18px "Roboto";')
        self.recent_layout.addWidget(title)
        if not items:
            empty = QLabel("Здесь будут отображаться ваши недавно\nпроанализированные позиции.")
            empty.setStyleSheet(f'color:{MUTED}; font: 15px "Roboto"; line-height: 140%;')
            self.recent_layout.addWidget(empty)
            return
        for result in items[:2]:
            move = result.get("best_move") or "без хода"
            fen = result.get("fen", "")
            line = QLabel(f"{move}  ·  {fen[:58]}")
            line.setStyleSheet(f'color:{MUTED}; font: 14px "Consolas";')
            self.recent_layout.addWidget(line)


class SettingsPage(QWidget):
    back_requested = Signal()
    select_region_requested = Signal()
    clear_region_requested = Signal()
    apply_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setStyleSheet("background: transparent;")
        root = QVBoxLayout(self)
        root.setContentsMargins(56, 88, 300, 42)
        root.setSpacing(18)

        header = QHBoxLayout()
        back = QPushButton("← Назад")
        back.clicked.connect(self.back_requested.emit)
        back.setCursor(Qt.PointingHandCursor)
        back.setFixedHeight(44)
        back.setStyleSheet(button_css(False))
        header.addWidget(back)
        title = QLabel("Настройки")
        title.setStyleSheet(f'color:{TEXT}; font: 800 34px "Roboto";')
        header.addWidget(title)
        header.addStretch()
        root.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setStyleSheet(
            """
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:vertical {
                background: transparent;
                width: 8px;
                margin: 4px 0 4px 0;
            }
            QScrollBar::handle:vertical {
                background: rgba(255,255,255,0.18);
                border-radius: 4px;
                min-height: 34px;
            }
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {
                height: 0;
                background: transparent;
            }
            """
        )
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        settings_layout = QVBoxLayout(content)
        settings_layout.setContentsMargins(0, 0, 10, 0)
        settings_layout.setSpacing(16)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        self.stockfish_edit = QLineEdit()
        self.region_label = QLabel()
        self.region_hint = QLabel()
        self.auto_check = QCheckBox("Включить авто-анализ")
        self.interval_spin = QDoubleSpinBox()
        self.overlay_check = QCheckBox("Показывать подсказку хода поверх экрана")
        self.engine_options_panel = None
        self.engine_options_button = None
        self.engine_options_content = None
        self.engine_options_anim = None
        self.engine_options_expanded = False
        self.engine_apply_button = None
        self.uci_elo_spin = QSpinBox()
        self.show_depth_check = QCheckBox("Показывать глубину анализа")
        self.show_eval_check = QCheckBox("Показывать оценку позиции")
        self.hint_stability_control = SegmentedNumberControl()
        self.multi_pv_control = SegmentedNumberControl()
        self.player_side_control = SegmentedChoiceControl([
            ("auto", "Авто"),
            ("white", "Белые"),
            ("black", "Чёрные"),
        ])
        self.analysis_mode_control = SegmentedChoiceControl([
            ("fast", "Быстро"),
            ("balanced", "Баланс"),
            ("accurate", "Точно"),
            ("deep", "Глубоко"),
        ])

        self._add_stockfish(settings_layout)
        self._add_region(settings_layout)
        self._add_auto(settings_layout)
        self._add_overlay(settings_layout)
        settings_layout.addStretch()

    def _section(self, title: str, subtitle: str) -> QFrame:
        frame = QFrame()
        frame.setObjectName("SettingsSection")
        frame.setStyleSheet(section_css())
        add_shadow(frame, 22, 8, 65)
        box = QVBoxLayout(frame)
        box.setContentsMargins(24, 20, 24, 20)
        head = QLabel(title)
        head.setStyleSheet(f'color:{TEXT}; font: 700 20px "Roboto";')
        box.addWidget(head)
        sub = QLabel(subtitle)
        sub.setWordWrap(True)
        sub.setStyleSheet(f'color:{MUTED}; font: 15px "Roboto";')
        box.addWidget(sub)
        return frame

    def _add_stockfish(self, root):
        frame = self._section("Stockfish Engine", "Путь к stockfish.exe")
        box = frame.layout()
        row = QHBoxLayout()
        self.stockfish_edit.setStyleSheet(input_css())
        row.addWidget(self.stockfish_edit, 1)
        browse = QPushButton("Обзор")
        browse.clicked.connect(self._browse_stockfish)
        browse.setCursor(Qt.PointingHandCursor)
        browse.setStyleSheet(button_css(True))
        row.addWidget(browse)
        self.engine_options_button = QPushButton("Параметры")
        self.engine_options_button.clicked.connect(self._toggle_engine_options)
        self.engine_options_button.setCursor(Qt.PointingHandCursor)
        self.engine_options_button.setStyleSheet(button_css(False))
        row.addWidget(self.engine_options_button)
        box.addLayout(row)
        self._add_engine_options(box)
        root.addWidget(frame)

    def _add_engine_options(self, box):
        self.engine_options_panel = QWidget()
        self.engine_options_panel.setObjectName("EngineOptions")
        self.engine_options_panel.setStyleSheet(
            """
            #EngineOptions {
                background: rgba(4,9,14,0.42);
                border: 1px solid rgba(255,255,255,0.08);
                border-radius: 10px;
            }
            QLabel { background: transparent; border: none; }
            QCheckBox { border: none; }
            """
        )
        self.engine_options_panel.setMaximumHeight(0)
        self.engine_options_panel.setMinimumHeight(0)
        self.engine_options_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        outer = QVBoxLayout(self.engine_options_panel)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.engine_options_content = QWidget()
        panel = QVBoxLayout(self.engine_options_content)
        panel.setContentsMargins(20, 18, 20, 18)
        panel.setSpacing(8)

        self.uci_elo_spin.setRange(1320, 3190)
        self.uci_elo_spin.setSingleStep(50)
        self.uci_elo_spin.setStyleSheet(input_css())
        panel.addWidget(self._option_row("Рейтинг движка", self.uci_elo_spin))
        panel.addWidget(self._option_row("Сторона игрока", self.player_side_control))
        panel.addWidget(self._option_row("Скорость анализа", self.analysis_mode_control))

        self.show_depth_check.setStyleSheet(check_css())
        self.show_eval_check.setStyleSheet(check_css())
        self.show_depth_check.setFixedHeight(34)
        self.show_eval_check.setFixedHeight(34)
        panel.addWidget(self.show_depth_check)
        panel.addWidget(self.show_eval_check)

        panel.addWidget(self._option_row("Подтверждений перед подсказкой", self.hint_stability_control))

        panel.addWidget(self._option_row("Варианты анализов хода", self.multi_pv_control))

        apply_row = QHBoxLayout()
        apply_row.setContentsMargins(0, 8, 0, 0)
        apply_row.addStretch()
        self.engine_apply_button = QPushButton("Применить")
        self.engine_apply_button.clicked.connect(self.apply_requested.emit)
        self.engine_apply_button.setCursor(Qt.PointingHandCursor)
        self.engine_apply_button.setFixedHeight(42)
        self.engine_apply_button.setStyleSheet(button_css(True))
        apply_row.addWidget(self.engine_apply_button)
        panel.addLayout(apply_row)

        self._connect_engine_option_changes()

        outer.addWidget(self.engine_options_content)
        box.addWidget(self.engine_options_panel)

    def _option_row(self, text: str, widget: QWidget) -> QWidget:
        container = QWidget()
        container.setFixedHeight(42)
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        label = QLabel(text)
        label.setMinimumWidth(250)
        label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        label.setWordWrap(False)
        label.setStyleSheet(f'color:{MUTED}; font: 15px "Roboto";')
        row.addWidget(label)
        widget.setFixedWidth(330 if isinstance(widget, SegmentedChoiceControl) else 120)
        widget.setFixedHeight(36)
        row.addWidget(widget)
        return container

    def _toggle_engine_options(self):
        self.engine_options_expanded = not self.engine_options_expanded
        self.engine_options_button.setText("Скрыть" if self.engine_options_expanded else "Параметры")

        full_height = self.engine_options_content.sizeHint().height() + 4
        start_height = self.engine_options_panel.height()
        target_height = full_height if self.engine_options_expanded else 0

        self.engine_options_anim = QPropertyAnimation(self.engine_options_panel, b"maximumHeight", self)
        self.engine_options_anim.setDuration(220)
        self.engine_options_anim.setStartValue(start_height)
        self.engine_options_anim.setEndValue(target_height)
        self.engine_options_anim.setEasingCurve(QEasingCurve.OutCubic)
        if self.engine_options_expanded:
            self.engine_options_panel.setMinimumHeight(0)
        else:
            self.engine_options_panel.setMinimumHeight(0)
            self.engine_options_panel.setMaximumHeight(start_height)
        self.engine_options_anim.finished.connect(lambda: self._finish_engine_options_animation(target_height))
        self.engine_options_anim.start()

    def _finish_engine_options_animation(self, target_height: int):
        self.engine_options_panel.setMinimumHeight(target_height)
        self.engine_options_panel.setMaximumHeight(target_height)
        self.engine_options_panel.updateGeometry()

    def _connect_engine_option_changes(self):
        self.stockfish_edit.textChanged.connect(self._mark_engine_options_dirty)
        self.uci_elo_spin.valueChanged.connect(self._mark_engine_options_dirty)
        self.show_depth_check.toggled.connect(self._mark_engine_options_dirty)
        self.show_eval_check.toggled.connect(self._mark_engine_options_dirty)
        self.hint_stability_control.value_changed.connect(self._mark_engine_options_dirty)
        self.multi_pv_control.value_changed.connect(self._mark_engine_options_dirty)
        self.player_side_control.value_changed.connect(self._mark_engine_options_dirty)
        self.analysis_mode_control.value_changed.connect(self._mark_engine_options_dirty)

    def _mark_engine_options_dirty(self, *args):
        if self.engine_apply_button:
            self.engine_apply_button.setText("Применить")
            self.engine_apply_button.setStyleSheet(button_css(True))

    def mark_engine_options_applied(self):
        if self.engine_apply_button:
            self.engine_apply_button.setText("Применено")
            self.engine_apply_button.setStyleSheet(button_css(False))

    def _add_region(self, root):
        frame = self._section("Board Region", "Выберите доску вручную или оставьте пусто для поиска по экрану.")
        box = frame.layout()
        self.region_label.setStyleSheet(input_css())
        self.region_label.setMinimumHeight(44)
        box.addWidget(self.region_label)
        self.region_hint.setStyleSheet('color:#f0c47d; font: 14px "Roboto";')
        box.addWidget(self.region_hint)
        row = QHBoxLayout()
        select = QPushButton("Выбрать область")
        select.clicked.connect(self.select_region_requested.emit)
        select.setCursor(Qt.PointingHandCursor)
        select.setStyleSheet(button_css(True))
        row.addWidget(select)
        clear = QPushButton("Очистить")
        clear.clicked.connect(self.clear_region_requested.emit)
        clear.setCursor(Qt.PointingHandCursor)
        clear.setStyleSheet(button_css(False))
        row.addWidget(clear)
        row.addStretch()
        box.addLayout(row)
        root.addWidget(frame)

    def _add_auto(self, root):
        frame = self._section("Auto-Update", "Автоматически анализировать позицию через заданный интервал.")
        box = frame.layout()
        self.auto_check.setStyleSheet(check_css())
        box.addWidget(self.auto_check)
        row = QHBoxLayout()
        label = QLabel("Интервал, сек:")
        label.setStyleSheet(f'color:{MUTED}; font: 15px "Roboto";')
        row.addWidget(label)
        self.interval_spin.setRange(0.5, 10.0)
        self.interval_spin.setSingleStep(0.5)
        self.interval_spin.setStyleSheet(input_css())
        row.addWidget(self.interval_spin)
        row.addStretch()
        box.addLayout(row)
        root.addWidget(frame)

    def _add_overlay(self, root):
        frame = self._section("Overlay Display", "Показывать лучший ход отдельным оверлеем.")
        box = frame.layout()
        self.overlay_check.setStyleSheet(check_css())
        box.addWidget(self.overlay_check)
        root.addWidget(frame)

    def _browse_stockfish(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите Stockfish",
            app_root(),
            "Executable files (*.exe);;All files (*.*)",
        )
        if filename:
            self.stockfish_edit.setText(filename)

    def load_settings(self, settings: dict):
        self.stockfish_edit.setText(settings["stockfish_path"])
        self.auto_check.setChecked(bool(settings["auto_update"]))
        self.interval_spin.setValue(float(settings["update_interval"]))
        self.overlay_check.setChecked(bool(settings["overlay_enabled"]))
        self.uci_elo_spin.setValue(int(settings["uci_elo"]))
        self.player_side_control.setValue(settings["player_side"])
        self.analysis_mode_control.setValue(settings["analysis_mode"])
        self.show_depth_check.setChecked(bool(settings["show_depth"]))
        self.show_eval_check.setChecked(bool(settings["show_evaluation"]))
        self.hint_stability_control.setValue(int(settings["hint_stability"]))
        self.multi_pv_control.setValue(int(settings["multi_pv"]))
        self.update_region(settings["region"])

    def collect(self, settings: dict):
        settings["stockfish_path"] = self.stockfish_edit.text()
        settings["auto_update"] = self.auto_check.isChecked()
        settings["update_interval"] = self.interval_spin.value()
        settings["overlay_enabled"] = self.overlay_check.isChecked()
        settings["uci_elo"] = self.uci_elo_spin.value()
        settings["player_side"] = self.player_side_control.value()
        settings["analysis_mode"] = self.analysis_mode_control.value()
        settings["show_depth"] = self.show_depth_check.isChecked()
        settings["show_evaluation"] = self.show_eval_check.isChecked()
        settings["hint_stability"] = self.hint_stability_control.value()
        settings["multi_pv"] = self.multi_pv_control.value()

    def update_region(self, region):
        if region is None:
            self.region_label.setText("Region: Auto-search on full screen")
            self.region_hint.setText("Авто-поиск включён: ChessBot будет искать доску на экране.")
        else:
            self.region_label.setText(f"Region: X={region[0]}, Y={region[1]}, W={region[2]}, H={region[3]}")
            self.region_hint.setText(f"Фиксированная область: {region[2]}x{region[3]} px")


class EmptyPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setStyleSheet("background: transparent;")


class AnalysisPage(QWidget):
    back_requested = Signal()
    start_requested = Signal()
    stop_requested = Signal()
    settings_requested = Signal()

    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(56, 96, 420, 48)
        root.setSpacing(18)

        header = QHBoxLayout()
        back = QPushButton("← Главная")
        back.clicked.connect(self.back_requested.emit)
        back.setCursor(Qt.PointingHandCursor)
        back.setStyleSheet(button_css(False))
        header.addWidget(back)
        self.status_label = QLabel("Готово")
        self.status_label.setStyleSheet('color:#4ade80; font: 700 19px "Roboto";')
        header.addWidget(self.status_label)
        header.addStretch()
        self.engine_label = QLabel("Engine: Checking...")
        self.engine_label.setStyleSheet(f'color:{MUTED}; font: 15px "Roboto";')
        header.addWidget(self.engine_label)
        root.addLayout(header)

        result_box = QFrame()
        result_box.setObjectName("ResultBox")
        result_box.setStyleSheet(section_css())
        add_shadow(result_box, 24, 10, 80)
        box = QVBoxLayout(result_box)
        box.setContentsMargins(24, 24, 24, 24)
        title = QLabel("Анализ позиции")
        title.setStyleSheet(f'color:{TEXT}; font: 800 30px "Roboto";')
        box.addWidget(title)
        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setMinimumHeight(340)
        self.result_text.setStyleSheet(
            """
            QTextEdit {
                color: #f5f7fb;
                background: rgba(4, 9, 14, 0.58);
                border: 1px solid rgba(255,255,255,0.09);
                border-radius: 10px;
                padding: 16px;
                font: 15px "Consolas";
            }
            """
        )
        self.result_text.setText("Нажмите «Начать анализ», чтобы распознать доску на экране.")
        box.addWidget(self.result_text)
        root.addWidget(result_box, 1)

        actions = QHBoxLayout()
        self.start_btn = QPushButton("Начать анализ")
        self.start_btn.clicked.connect(self.start_requested.emit)
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.setStyleSheet(button_css(True))
        actions.addWidget(self.start_btn)
        self.stop_btn = QPushButton("Стоп")
        self.stop_btn.clicked.connect(self.stop_requested.emit)
        self.stop_btn.setCursor(Qt.PointingHandCursor)
        self.stop_btn.setEnabled(False)
        self.stop_btn.setStyleSheet(button_css(False))
        actions.addWidget(self.stop_btn)
        actions.addStretch()
        settings = QPushButton("Настройки")
        settings.clicked.connect(self.settings_requested.emit)
        settings.setCursor(Qt.PointingHandCursor)
        settings.setStyleSheet(button_css(False))
        actions.addWidget(settings)
        root.addLayout(actions)

    def set_running(self, running: bool):
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)

    def set_status(self, text: str, color: str = "#4ade80"):
        self.status_label.setText(text)
        self.status_label.setStyleSheet(f'color:{color}; font: 700 19px "Roboto";')

    def show_result(self, result, region_is_auto: bool, show_evaluation: bool = True, show_depth: bool = True):
        if result is None:
            message = [
                "Не удалось проанализировать позицию.\n\n",
                "Проверьте:\n",
                "  - шахматная доска видна на экране\n",
                "  - выбранная область покрывает всю доску\n",
                "  - фигуры хорошо различимы\n",
                "  - Stockfish доступен\n",
            ]
            if region_is_auto:
                message.append("\nСовет: откройте настройки и выделите только доску.")
            else:
                message.append("\nСовет: убедитесь, что выбранная область содержит доску целиком.")
            self.result_text.setText("".join(message))
            self.set_status("Анализ не удался", "#ef4444")
            return

        side = "чёрные" if result.get("player_side") == "black" else "белые"
        engine_rating = int(getattr(self, "engine_rating", 3190))
        lines = [f"FEN: {result['fen']}\n"]
        lines.append(f"Сторона игрока: {side}\n")
        if engine_rating >= 3190:
            lines.append("Рейтинг движка: максимум\n")
        else:
            lines.append(f"Рейтинг движка: {engine_rating} Elo\n")
        lines.append(f"Best move: {result['best_move'] or 'N/A'}\n")
        if show_evaluation and result["evaluation"] is not None:
            if result["mate_in"]:
                lines.append(f"Оценка для вас: M{result['mate_in']:+d}\n")
            else:
                sign = "+" if result["evaluation"] >= 0 else ""
                lines.append(f"Оценка для вас: {sign}{result['evaluation']:.2f}\n")
        if show_depth and result["depth"]:
            lines.append(f"Depth: {result['depth']}\n")
        if result.get("lines"):
            lines.append("\nВарианты:\n")
            for index, line in enumerate(result["lines"][:3], 1):
                score = ""
                if show_evaluation:
                    if line.evaluation_type == "mate" and line.mate_in is not None:
                        score = f" M{line.mate_in:+d}"
                    else:
                        sign = "+" if line.evaluation >= 0 else ""
                        score = f" {sign}{line.evaluation:.2f}"
                pv = " ".join(line.pv[:5])
                lines.append(f"{index}. {line.move}{score}  {pv}\n")
        self.result_text.setText("".join(lines))
        if result["best_move"]:
            self.set_status(f"Лучший ход: {result['best_move']}", "#4ade80")
        else:
            self.set_status("Анализ завершён", "#4ade80")


class TitleButton(QPushButton):
    def __init__(self, text: str):
        super().__init__(text)
        self.setFixedSize(42, 38)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(
            """
            QPushButton {
                color: #d6dbe3;
                background: transparent;
                border: none;
                border-radius: 8px;
                font: 22px "Roboto";
            }
            QPushButton:hover { background: rgba(255,255,255,0.08); }
            """
        )


class ChessBotWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Chess Assistant")
        self.setMinimumSize(1180, 760)
        self.resize(1536, 1024)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self._drag_pos: Optional[QPoint] = None
        self.worker: Optional[AnalysisWorker] = None
        self.recent_results = []
        self.move_overlay = MoveArrowOverlay()
        self._stable_move = None
        self._stable_move_count = 0

        self.settings = self._load_settings()

        self.shell = Shell()
        self.sidebar = Sidebar()
        self.stack = QStackedWidget()
        self.home_page = HomePage()
        self.settings_page = SettingsPage()
        self.analysis_page = AnalysisPage()
        self.analysis_page.engine_rating = int(self.settings.get("uci_elo", 3190))
        self.empty_pages = {
            "learning": EmptyPage(),
            "stats": EmptyPage(),
            "tasks": EmptyPage(),
        }
        self.stack.addWidget(self.home_page)
        for page in self.empty_pages.values():
            self.stack.addWidget(page)
        self.stack.addWidget(self.analysis_page)
        self.stack.addWidget(self.settings_page)

        shell_layout = QHBoxLayout(self.shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        shell_layout.addWidget(self.sidebar)
        shell_layout.addWidget(self.stack, 1)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.shell)

        self._build_title_buttons()
        self._connect_signals()
        self.settings_page.load_settings(self.settings)
        self._show_page("home")

    def _build_title_buttons(self):
        self.title_controls = QWidget(self)
        row = QHBoxLayout(self.title_controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        theme = TitleButton("☼")
        theme.setToolTip("Тема")
        row.addWidget(theme)
        minimize = TitleButton("−")
        minimize.clicked.connect(self.showMinimized)
        minimize.setToolTip("Свернуть")
        row.addWidget(minimize)
        self.maximize_btn = TitleButton("□")
        self.maximize_btn.clicked.connect(self._toggle_maximize)
        self.maximize_btn.setToolTip("Развернуть")
        row.addWidget(self.maximize_btn)
        close = TitleButton("×")
        close.clicked.connect(self.close)
        close.setToolTip("Закрыть")
        row.addWidget(close)
        self.title_controls.setFixedSize(230, 46)
        self.title_controls.raise_()

    def _connect_signals(self):
        self.sidebar.navigate.connect(self._handle_nav)
        self.home_page.start_requested.connect(self._start_analysis)
        self.home_page.analysis_requested.connect(lambda: self._show_page("analysis"))
        self.home_page.feature_requested.connect(self._handle_nav)
        self.settings_page.back_requested.connect(lambda: self._show_page("home"))
        self.settings_page.select_region_requested.connect(self._select_region)
        self.settings_page.clear_region_requested.connect(self._clear_region)
        self.settings_page.apply_requested.connect(self._apply_settings_now)
        self.analysis_page.back_requested.connect(self._go_home)
        self.analysis_page.start_requested.connect(self._start_analysis)
        self.analysis_page.stop_requested.connect(self._stop_analysis)
        self.analysis_page.settings_requested.connect(lambda: self._show_page("settings"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.title_controls.move(self.width() - self.title_controls.width() - 22, 22)
        self.title_controls.raise_()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() < 72:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos and event.buttons() & Qt.LeftButton and not self.isMaximized():
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def _toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
            self.maximize_btn.setText("□")
        else:
            self.showMaximized()
            self.maximize_btn.setText("❐")

    def _settings_path(self) -> str:
        return os.path.join(app_root(), "settings.json")

    def _load_settings(self) -> dict:
        defaults = {
            "stockfish_path": config.STOCKFISH_CONFIG.get("executable_name", "stockfish.exe"),
            "region": config.SCREEN_CAPTURE_CONFIG.get("default_region"),
            "auto_update": False,
            "update_interval": config.SCREEN_CAPTURE_CONFIG.get("default_fps", 2),
            "overlay_enabled": config.DISPLAY_CONFIG.get("enabled", False),
            "uci_elo": config.STOCKFISH_CONFIG.get("uci_elo", 3190),
            "player_side": config.STOCKFISH_CONFIG.get("player_side", "auto"),
            "analysis_mode": config.STOCKFISH_CONFIG.get("analysis_mode", "balanced"),
            "show_depth": config.DISPLAY_CONFIG.get("show_depth", True),
            "show_evaluation": config.DISPLAY_CONFIG.get("show_evaluation", True),
            "hint_stability": config.STOCKFISH_CONFIG.get("hint_stability", 1),
            "multi_pv": config.STOCKFISH_CONFIG.get("multi_pv", 1),
        }
        path = self._settings_path()
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as file:
                    defaults.update(json.load(file))
            except Exception:
                pass
        if "hint_stability" not in defaults:
            defaults["hint_stability"] = 1
        defaults.pop("minimum_confidence", None)
        defaults["hint_stability"] = max(1, min(3, int(defaults.get("hint_stability", 1))))
        defaults["multi_pv"] = max(1, min(3, int(defaults.get("multi_pv", 1))))
        if defaults.get("player_side") not in ("auto", "white", "black"):
            defaults["player_side"] = "auto"
        if defaults.get("analysis_mode") not in config.ANALYSIS_MODES:
            defaults["analysis_mode"] = "balanced"
        return defaults

    def _save_settings(self):
        try:
            with open(self._settings_path(), "w", encoding="utf-8") as file:
                json.dump(self.settings, file, indent=2)
        except Exception as exc:
            QMessageBox.warning(self, "Settings", f"Не удалось сохранить настройки:\n{exc}")

    def _collect_settings(self):
        self.settings_page.collect(self.settings)

    def _apply_settings_now(self):
        was_running = bool(self.worker and self.worker.isRunning())
        self._collect_settings()
        self._save_settings()
        self._apply_runtime_config()
        self.settings_page.mark_engine_options_applied()

        if was_running:
            self._stop_analysis(update_status=False)
            self._start_analysis()

    def _show_page(self, page: str):
        if page == "home":
            self.stack.setCurrentWidget(self.home_page)
        elif page in self.empty_pages:
            self.stack.setCurrentWidget(self.empty_pages[page])
        elif page == "analysis":
            self.stack.setCurrentWidget(self.analysis_page)
        elif page == "settings":
            self.stack.setCurrentWidget(self.settings_page)
        self.sidebar.set_active(page)

    def _handle_nav(self, page: str):
        self._show_page(page)

    def _go_home(self):
        self._stop_analysis()
        self._show_page("home")

    def _select_region(self):
        self.hide()
        QApplication.processEvents()
        try:
            region = select_region_interactive()
            if region:
                self.settings["region"] = region
                self.settings_page.update_region(region)
                self._save_settings()
        finally:
            self.show()
            self.raise_()
            self.activateWindow()

    def _clear_region(self):
        self.settings["region"] = None
        self.settings_page.update_region(None)
        self._save_settings()

    def _apply_runtime_config(self):
        config.STOCKFISH_CONFIG["executable_name"] = self.settings["stockfish_path"]
        config.SCREEN_CAPTURE_CONFIG["default_region"] = self.settings["region"]
        config.SCREEN_CAPTURE_CONFIG["default_fps"] = self.settings["update_interval"]
        config.DISPLAY_CONFIG["enabled"] = self.settings["overlay_enabled"]
        config.DISPLAY_CONFIG["show_depth"] = self.settings["show_depth"]
        config.DISPLAY_CONFIG["show_evaluation"] = self.settings["show_evaluation"]
        config.STOCKFISH_CONFIG["uci_elo"] = self.settings["uci_elo"]
        config.STOCKFISH_CONFIG["player_side"] = self.settings["player_side"]
        config.STOCKFISH_CONFIG["analysis_mode"] = self.settings["analysis_mode"]
        config.STOCKFISH_CONFIG["movetime_ms"] = config.ANALYSIS_MODES[self.settings["analysis_mode"]]["movetime_ms"]
        config.STOCKFISH_CONFIG["hint_stability"] = self.settings["hint_stability"]
        config.STOCKFISH_CONFIG["multi_pv"] = self.settings["multi_pv"]
        self.analysis_page.engine_rating = int(self.settings.get("uci_elo", 3190))

    def _resolve_region(self):
        if self.settings["region"] is not None:
            return tuple(self.settings["region"]), True

        import mss

        sct = mss.mss()
        mon = sct.monitors[1]
        sct.close()
        return (mon["left"], mon["top"], mon["width"], mon["height"]), False

    def _start_analysis(self):
        if self.worker and self.worker.isRunning():
            return
        self._collect_settings()
        self._save_settings()
        self._apply_runtime_config()
        self._show_page("analysis")

        try:
            region, assume_board_region = self._resolve_region()
        except Exception as exc:
            self.analysis_page.set_status(f"Ошибка экрана: {exc}", "#ef4444")
            return

        self.worker = AnalysisWorker(self.settings, region, assume_board_region)
        self.worker.status_changed.connect(self.analysis_page.set_status)
        self.worker.result_ready.connect(self._show_result)
        self.worker.finished_cleanly.connect(self._analysis_finished)
        self.analysis_page.set_running(True)
        self.analysis_page.set_status("Подготовка анализа...", "#4ade80")
        self.worker.start()

    def _show_result(self, result):
        self.analysis_page.show_result(
            result,
            self.settings["region"] is None,
            self.settings.get("show_evaluation", True),
            self.settings.get("show_depth", True),
        )
        if not result:
            self.move_overlay.hide()
            return

        if self.settings.get("overlay_enabled"):
            if self._is_stable_hint(result.get("best_move")):
                self.move_overlay.show_move(
                    result.get("best_move"),
                    result.get("board_region"),
                    result.get("board_is_flipped", False),
                )
        else:
            self.move_overlay.hide()
        self.recent_results.insert(0, result)
        self.recent_results = self.recent_results[:5]
        self.home_page.update_recent(self.recent_results)
        if result.get("best_move"):
            self.analysis_page.engine_label.setText("Engine: Ready")
        else:
            self.analysis_page.engine_label.setText("Engine: N/A")

    def _is_stable_hint(self, best_move: Optional[str]) -> bool:
        if not best_move:
            self._stable_move = None
            self._stable_move_count = 0
            self.move_overlay.hide()
            return False

        if best_move == self._stable_move:
            self._stable_move_count += 1
        else:
            self._stable_move = best_move
            self._stable_move_count = 1

        required = max(1, int(self.settings.get("hint_stability", 1)))
        return self._stable_move_count >= required

    def _analysis_finished(self):
        self.analysis_page.set_running(False)
        if self.worker and not self.settings["auto_update"]:
            self.worker = None

    def _stop_analysis(self, update_status: bool = True):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(3000)
        self.worker = None
        self.move_overlay.hide()
        self._stable_move = None
        self._stable_move_count = 0
        self.analysis_page.set_running(False)
        if update_status:
            self.analysis_page.set_status("Остановлено", "#f0c47d")

    def closeEvent(self, event):
        self._stop_analysis()
        self.move_overlay.close()
        event.accept()


def button_css(primary: bool) -> str:
    if primary:
        return """
        QPushButton {
            color: #101820;
            background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #f0c47d, stop:1 #c9964d);
            border: 1px solid rgba(255,255,255,0.16);
            border-radius: 10px;
            padding: 10px 20px;
            font: 700 15px "Roboto";
        }
        QPushButton:hover { background: #f2cb84; }
        QPushButton:disabled { color: rgba(16,24,32,0.45); background: rgba(201,150,77,0.45); }
        """
    return """
    QPushButton {
        color: #d8dde5;
        background: rgba(255,255,255,0.05);
        border: 1px solid rgba(255,255,255,0.10);
        border-radius: 10px;
        padding: 10px 20px;
        font: 600 15px "Roboto";
    }
    QPushButton:hover { border-color: rgba(227,174,98,0.48); }
    QPushButton:disabled { color: rgba(216,221,229,0.35); }
    """


def section_css() -> str:
    return """
    #SettingsSection {
        background: rgba(22,28,34,0.72);
        border: 1px solid rgba(255,255,255,0.10);
        border-radius: 14px;
    }
    QLabel { background: transparent; border: none; }
    """


def input_css() -> str:
    return """
    QLineEdit, QLabel, QDoubleSpinBox, QSpinBox {
        color: #f5f7fb;
        background: rgba(4,9,14,0.55);
        border: 1px solid rgba(255,255,255,0.10);
        border-radius: 9px;
        padding: 7px 10px;
        font: 15px "Roboto";
    }
    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
        width: 18px;
        border: none;
        background: transparent;
    }
    """


def check_css() -> str:
    return """
    QCheckBox {
        color: #f5f7fb;
        background: transparent;
        font: 15px "Roboto";
        spacing: 10px;
    }
    QCheckBox::indicator {
        width: 18px;
        height: 18px;
        border: 1px solid rgba(255,255,255,0.25);
        border-radius: 4px;
        background: rgba(4,9,14,0.55);
    }
    QCheckBox::indicator:checked {
        background: #e3ae62;
        border-color: #e3ae62;
    }
    """

