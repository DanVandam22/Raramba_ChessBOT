"""
Screen capture module for ChessBot
Handles region selection and image capture
"""

import numpy as np
import cv2
from typing import Optional, Tuple
import logging
import threading

logger = logging.getLogger(__name__)


class ScreenCapture:
    """Handles screen capture and region selection for chess board detection."""

    def __init__(self):
        try:
            import mss
            self._mss = mss
            self._thread_local = threading.local()
            logger.info("MSS screen capture initialized")
        except ImportError:
            logger.error("mss library not found. Install with: pip install mss")
            raise

    def _get_sct(self):
        """Create one MSS instance per thread because MSS uses thread-local state."""
        if not hasattr(self._thread_local, "sct"):
            self._thread_local.sct = self._mss.mss()
        return self._thread_local.sct

    def capture_screen(self, region: Optional[Tuple[int, int, int, int]] = None) -> np.ndarray:
        """
        Capture the screen or a specific region.

        Args:
            region: Optional tuple (x, y, width, height). None = full screen.

        Returns:
            numpy array (BGRA format from MSS)
        """
        try:
            sct = self._get_sct()
            if region is None:
                monitor = sct.monitors[1]
            else:
                x, y, w, h = region
                monitor = {"left": x, "top": y, "width": w, "height": h}

            screenshot = sct.grab(monitor)
            return np.array(screenshot)
        except Exception as e:
            logger.error(f"Screen capture failed: {e}")
            raise

    def capture_board_region(self, x: int, y: int, width: int, height: int) -> np.ndarray:
        """Capture a specific board region."""
        return self.capture_screen((x, y, width, height))

    def get_monitor_info(self) -> list:
        """Get information about all monitors."""
        return self._get_sct().monitors

    def close(self):
        """Clean up resources."""
        try:
            sct = getattr(self._thread_local, "sct", None)
            if sct is not None:
                sct.close()
                del self._thread_local.sct
        except Exception:
            pass


def select_region_interactive() -> Optional[Tuple[int, int, int, int]]:
    """
    Interactive region selection using OpenCV.
    Draw a rectangle to select the chess board area.

    Returns:
        Tuple (x, y, width, height) or None if cancelled
    """
    import mss

    print("Capturing full screen for region selection...")
    sct = mss.mss()
    full_screen = np.array(sct.grab(sct.monitors[1]))
    sct.close()

    # Convert BGRA to BGR for OpenCV
    frame = cv2.cvtColor(full_screen, cv2.COLOR_BGRA2BGR)

    selection = {"start": None, "end": None}
    roi = None

    def mouse_callback(event, mx, my, flags, param):
        nonlocal roi
        if event == cv2.EVENT_LBUTTONDOWN:
            selection["start"] = (mx, my)
            selection["end"] = (mx, my)
        elif event == cv2.EVENT_MOUSEMOVE and selection["start"]:
            selection["end"] = (mx, my)
        elif event == cv2.EVENT_LBUTTONUP:
            selection["end"] = (mx, my)
            x1 = min(selection["start"][0], selection["end"][0])
            y1 = min(selection["start"][1], selection["end"][1])
            x2 = max(selection["start"][0], selection["end"][0])
            y2 = max(selection["start"][1], selection["end"][1])
            roi = (x1, y1, x2 - x1, y2 - y1)

    window_name = "Select Chess Board Region (Press ENTER to confirm, ESC to cancel)"
    cv2.namedWindow(window_name)
    cv2.setMouseCallback(window_name, mouse_callback)

    while True:
        display = frame.copy()
        if selection["start"] and selection["end"]:
            sx, sy = selection["start"]
            ex, ey = selection["end"]
            cv2.rectangle(display, (sx, sy), (ex, ey), (0, 255, 0), 2)
            if roi:
                rx, ry, rw, rh = roi
                cv2.putText(display, f"Selected: {rw}x{rh}", (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

        cv2.imshow(window_name, display)
        key = cv2.waitKey(1) & 0xFF

        if key == 13 and roi:  # Enter
            break
        elif key == 27:  # Escape
            roi = None
            break

    cv2.destroyAllWindows()

    if roi:
        logger.info(f"Region selected: {roi}")
    return roi


def validate_region(region: Tuple[int, int, int, int]) -> bool:
    """Validate that a region is suitable for chess board detection."""
    x, y, w, h = region
    if w < 200 or h < 200:
        logger.warning(f"Region too small: {w}x{h}. Minimum recommended: 400x400")
        return False
    if w != h:
        logger.warning(f"Region is not square: {w}x{h}. Chess board should be square.")
    return True
