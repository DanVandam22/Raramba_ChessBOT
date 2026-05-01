"""
ChessBot - PySide6 desktop chess assistant.
"""

import sys

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QFontDatabase, QIcon

from core import setup_logging
from pyside_ui import ChessBotWindow, asset_path


APP_FONT_FAMILY = "Roboto"


def set_windows_app_id():
    if sys.platform != "win32":
        return

    try:
        import ctypes

        app_id = "ChessBot.ChessAssistant.Desktop"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def set_windows_window_icon(window, icon_path: str):
    if sys.platform != "win32":
        return

    try:
        import ctypes

        hwnd = int(window.winId())
        user32 = ctypes.windll.user32
        image_icon = 1
        lr_loadfromfile = 0x00000010
        wm_seticon = 0x0080
        icon_small = 0
        icon_big = 1
        sm_cxicon = 11
        sm_cyicon = 12
        sm_cxsmicon = 49
        sm_cysmicon = 50

        big_icon = user32.LoadImageW(
            None,
            icon_path,
            image_icon,
            user32.GetSystemMetrics(sm_cxicon),
            user32.GetSystemMetrics(sm_cyicon),
            lr_loadfromfile,
        )
        small_icon = user32.LoadImageW(
            None,
            icon_path,
            image_icon,
            user32.GetSystemMetrics(sm_cxsmicon),
            user32.GetSystemMetrics(sm_cysmicon),
            lr_loadfromfile,
        )

        if big_icon:
            user32.SendMessageW(hwnd, wm_seticon, icon_big, big_icon)
        if small_icon:
            user32.SendMessageW(hwnd, wm_seticon, icon_small, small_icon)

        window._native_icon_handles = (big_icon, small_icon)
    except Exception:
        pass


def load_app_font() -> str:
    font_path = asset_path("Roboto-VariableFont_wdth,wght.ttf")
    font_id = QFontDatabase.addApplicationFont(font_path)
    if font_id != -1:
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families:
            return families[0]
    return APP_FONT_FAMILY


def main():
    setup_logging()
    set_windows_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName("Chess Assistant")
    app.setOrganizationName("ChessBot")
    app.setFont(QFont(load_app_font(), 10))
    app.setWindowIcon(QIcon(asset_path("icon_logo.ico")))

    window = ChessBotWindow()
    window.setWindowIcon(QIcon(asset_path("icon_logo.ico")))
    window.show()
    set_windows_window_icon(window, asset_path("icon_logo.ico"))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
