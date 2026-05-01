"""
ChessBot - Chess board recognition and analysis using Stockfish
Configuration file
"""

# Stockfish configuration
STOCKFISH_CONFIG = {
    "executable_name": "stockfish.exe",  # Place stockfish.exe in project root
    "default_depth": 12,
    "movetime_ms": 450,
    "max_analysis_time": 10.0,
    "threads": 4,
    "uci_elo": 3190,
    "multi_pv": 1,
    "hint_stability": 1,
    "analysis_mode": "balanced",
    "player_side": "auto",
}

ANALYSIS_MODES = {
    "fast": {"label": "Быстро", "movetime_ms": 300},
    "balanced": {"label": "Баланс", "movetime_ms": 500},
    "accurate": {"label": "Точно", "movetime_ms": 1500},
    "deep": {"label": "Глубоко", "movetime_ms": 3000},
}

# Screen capture configuration
SCREEN_CAPTURE_CONFIG = {
    "default_fps": 2,  # Updates per second
    "default_region": None,  # None = full screen, tuple = (x, y, width, height)
}

# Board recognition configuration
BOARD_RECOGNITION_CONFIG = {
    "debug_mode": False,
}

# Display configuration (overlay)
DISPLAY_CONFIG = {
    "enabled": False,
    "font_size": 48,
    "position": "top-right",  # top-left, top-right, bottom-left, bottom-right
    "opacity": 0.8,
    "color": (0, 255, 0),  # RGB green
    "show_best_move": True,
    "show_evaluation": True,
    "show_depth": True,
}

# Logging configuration
LOG_CONFIG = {
    "level": "INFO",  # DEBUG, INFO, WARNING, ERROR
    "file": None,  # None = no file logging, or path to log file
    "console": True,
}
