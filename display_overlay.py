"""
Display overlay module for ChessBot
Shows best move and analysis on screen
"""

import os
import logging
from typing import Optional, Tuple
import platform

logger = logging.getLogger(__name__)


class OverlayDisplay:
    """Displays chess analysis as overlay on screen."""

    def __init__(self, config: dict):
        self.enabled = config.get("enabled", False)
        self.font_size = config.get("font_size", 48)
        self.position = config.get("position", "top-right")
        self.opacity = config.get("opacity", 0.8)
        self.color = config.get("color", (0, 255, 0))
        self.show_evaluation = config.get("show_evaluation", True)
        self.show_depth = config.get("show_depth", True)

        self._window_name = "ChessBot_Overlay"
        self._is_active = False

        if self.enabled:
            self._init_overlay()

    def _init_overlay(self):
        """Initialize overlay window."""
        try:
            import cv2
            cv2.namedWindow(self._window_name, cv2.WINDOW_NORMAL)
            cv2.setWindowProperty(self._window_name, cv2.WND_PROP_TOPMOST, 1)
            self._is_active = True
            logger.info("Overlay display initialized")
        except ImportError:
            logger.warning("OpenCV not available for overlay")
            self.enabled = False
        except Exception as e:
            logger.warning(f"Could not initialize overlay: {e}")
            self.enabled = False

    def show_analysis(self, best_move: Optional[str], evaluation: Optional[float] = None,
                     depth: Optional[int] = None, fen: Optional[str] = None):
        """Display analysis on overlay window."""
        if not self.enabled or not self._is_active:
            return

        import cv2
        import numpy as np

        # Create display image
        width, height = 600, 300
        display = np.zeros((height, width, 3), dtype=np.uint8)

        # Background with transparency effect
        alpha = int(self.opacity * 255)
        display[:] = (30, 30, 30)  # Dark background

        # Prepare text lines
        lines = []

        if best_move:
            move_text = f"Best: {best_move}"
            lines.append(move_text)

        if evaluation is not None:
            if abs(evaluation) > 100:
                eval_text = f"Mate in {int(evaluation)}"
            else:
                sign = "+" if evaluation >= 0 else ""
                eval_text = f"Eval: {sign}{evaluation:.2f}"
            lines.append(eval_text)

        if depth:
            lines.append(f"Depth: {depth}")

        if not lines:
            lines = ["No analysis"]

        # Draw text
        font = cv2.FONT_HERSHEY_SIMPLEX
        y_offset = 60

        for i, line in enumerate(lines):
            size = cv2.getTextSize(line, font, 1.2, 2)[0]
            x = (width - size[0]) // 2
            cv2.putText(display, line, (x, y_offset + i * 70),
                       font, 1.2, self.color, 2, cv2.LINE_AA)

        cv2.imshow(self._window_name, display)

    def show_best_move(self, best_move: str, evaluation: Optional[float] = None):
        """Display just the best move."""
        self.show_analysis(best_move, evaluation, depth=None, fen=None)

    def clear(self):
        """Clear the overlay."""
        if self.enabled and self._is_active:
            import cv2
            display = np.zeros((100, 400, 3), dtype=np.uint8)
            display[:] = (30, 30, 30)
            cv2.imshow(self._window_name, display)

    def close(self):
        """Close overlay window."""
        if self._is_active:
            import cv2
            cv2.destroyWindow(self._window_name)
            self._is_active = False

    def is_closed(self) -> bool:
        """Check if overlay window should close."""
        if not self._is_active:
            return True
        try:
            import cv2
            return cv2.waitKey(1) == 27  # ESC to close
        except:
            return False


class TextToSpeech:
    """Optional: speak moves using text-to-speech."""

    def __init__(self, enabled: bool = False):
        self.enabled = enabled
        if enabled:
            self._init_tts()

    def _init_tts(self):
        """Initialize TTS engine."""
        try:
            if platform.system() == "Windows":
                import pyttsx3
                self._engine = pyttsx3.init()
                self._engine.setProperty('rate', 150)
                self._enabled = True
            else:
                self._enabled = False
        except ImportError:
            logger.warning("pyttsx3 not available for speech")
            self.enabled = False
        except Exception as e:
            logger.warning(f"TTS init error: {e}")
            self.enabled = False

    def speak_move(self, move: str):
        """Speak a chess move (e.g., 'E4 to E5')."""
        if not self.enabled:
            return

        try:
            # Parse and speak move
            if len(move) >= 4:
                from_sq = move[:2]
                to_sq = move[2:4]
                text = f"{from_sq[0]}{from_sq[1]} to {to_sq[0]}{to_sq[1]}"
                if len(move) > 4:
                    promotion = move[4]
                    promotions = {'q': 'queen', 'r': 'rook', 'b': 'bishop', 'n': 'knight'}
                    text += f", promote to {promotions.get(promotion, 'queen')}"

                self._engine.say(text)
                self._engine.runAndWait()
        except Exception as e:
            logger.error(f"TTS error: {e}")

    def close(self):
        """Stop TTS engine."""
        if self.enabled:
            try:
                self._engine.stop()
            except:
                pass


def create_display(config: dict, tts_enabled: bool = False) -> Tuple[OverlayDisplay, Optional[TextToSpeech]]:
    """Factory to create display and optional TTS."""
    display = OverlayDisplay(config)
    tts = TextToSpeech(tts_enabled) if display.enabled else None
    return display, tts
