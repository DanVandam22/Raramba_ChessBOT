"""
Chess board recognition using the Image-to-FEN ML backend.
"""

import logging
from typing import Optional, Tuple

import chess
import numpy as np

from image_to_fen_backend import ImageToFenBackend

logger = logging.getLogger(__name__)


class BoardRecognizer:
    """Recognizes chess positions from screenshots."""

    def __init__(self, debug_mode: bool = False):
        self.debug_mode = debug_mode
        self._ml_backend = ImageToFenBackend()
        self.last_board_bbox: Optional[Tuple[int, int, int, int]] = None
        self.last_board_is_flipped: Optional[bool] = None

    def recognize_board(
        self,
        image: np.ndarray,
        assume_board_region: bool = False,
    ) -> Tuple[bool, Optional[str], Optional[np.ndarray]]:
        self.last_board_bbox = None
        self.last_board_is_flipped = None
        try:
            fen, cropped_rgb = self._ml_backend.recognize(
                image,
                num_tries=6 if assume_board_region else 4,
                auto_rotate_image=not assume_board_region,
                auto_rotate_board=True,
            )
            if not fen:
                logger.warning("Chess board not detected in image")
                return False, None, None

            self.last_board_bbox = self._ml_backend.last_board_bbox
            self.last_board_is_flipped = self._ml_backend.last_board_is_flipped
            debug_img = cropped_rgb if self.debug_mode else None
            return True, fen, debug_img
        except Exception as e:
            logger.error(f"Board recognition error: {e}")
            return False, None, None

    def validate_fen(self, fen: str) -> bool:
        try:
            board = chess.Board(fen)
        except ValueError:
            return False

        return board.is_valid()


def create_default_recognizer(debug: bool = False) -> BoardRecognizer:
    """Factory function to create a configured recognizer."""
    return BoardRecognizer(debug_mode=debug)
