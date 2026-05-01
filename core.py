"""
Core ChessBot analysis flow.
"""

import logging
import os
import time
from typing import Optional, Tuple

import chess

import config
from board_recognition import create_default_recognizer
from display_overlay import TextToSpeech
from screen_capture import ScreenCapture, validate_region
from stockfish_engine import create_engine, find_stockfish


def setup_logging():
    log_format = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(
        level=getattr(logging, config.LOG_CONFIG["level"]),
        format=log_format,
        handlers=[
            logging.StreamHandler() if config.LOG_CONFIG["console"] else logging.NullHandler(),
            logging.FileHandler(config.LOG_CONFIG["file"]) if config.LOG_CONFIG["file"] else logging.NullHandler(),
        ],
    )


logger = logging.getLogger(__name__)


class ChessBot:
    """Main ChessBot analysis application."""

    def __init__(
        self,
        region: Optional[Tuple[int, int, int, int]] = None,
        auto_update: bool = False,
        update_interval: float = 2.0,
        show_overlay: bool = False,
        use_tts: bool = False,
        assume_board_region: bool = False,
        player_side: str = "auto",
    ):
        self.region = region
        self.auto_update = auto_update
        self.update_interval = update_interval
        self._assume_board_region = assume_board_region
        self._player_side_mode = player_side
        self._running = False
        self._last_fen = None
        self._last_analysis = None
        self._analysis_cache = {}
        self._last_valid_fen = None
        self.last_error_code = None
        self.last_error_message = None

        try:
            self._capture = ScreenCapture()
        except ImportError as e:
            logger.error(f"Missing dependency: {e}")
            raise

        self._recognizer = create_default_recognizer(config.BOARD_RECOGNITION_CONFIG["debug_mode"])

        project_root = os.path.dirname(os.path.abspath(__file__))
        stockfish_path = find_stockfish(project_root)

        if stockfish_path:
            try:
                self._engine = create_engine(config.STOCKFISH_CONFIG)
                if self._engine is None:
                    logger.warning("Stockfish not available - analysis disabled")
                    self._engine = None
            except Exception as e:
                logger.error(f"Failed to initialize Stockfish: {e}")
                self._engine = None
        else:
            logger.warning("Stockfish executable not found - analysis disabled")
            self._engine = None

        # The PySide UI draws the move arrow itself. Do not create the old
        # OpenCV overlay window here; it is separate from the board arrow.
        self._tts = TextToSpeech(use_tts) if use_tts else None

    def set_region(self, region: Tuple[int, int, int, int]):
        if validate_region(region):
            self.region = region
            logger.info(f"Region updated: {region}")

    def capture_and_analyze(self) -> Optional[dict]:
        try:
            self.last_error_code = None
            self.last_error_message = None

            if self.region is None:
                return self._analysis_failed("no_region", "No region set", logger.error)

            screenshot = self._capture.capture_screen(self.region)
            if screenshot is None:
                return self._analysis_failed("capture_failed", "Screen capture failed", logger.error)

            success, fen, debug_img = self._recognizer.recognize_board(
                screenshot,
                assume_board_region=self._assume_board_region,
            )

            if not success or fen is None:
                return self._analysis_failed("recognition_failed", "Board recognition failed", logger.warning)

            player_side = self._detect_player_side()
            fen = self._set_fen_turn(fen, player_side)

            if not self._recognizer.validate_fen(fen):
                if self._last_valid_fen:
                    logger.warning(f"Invalid FEN, keeping last valid position available: {self._last_valid_fen}")
                return self._analysis_failed("invalid_fen", f"Invalid FEN: {fen}", logger.warning)

            self._last_valid_fen = fen

            if fen == self._last_fen:
                return self._last_analysis

            if fen in self._analysis_cache:
                self._last_fen = fen
                self._last_analysis = self._analysis_cache[fen]
                return self._last_analysis

            self._last_fen = fen

            if self._engine and self._engine.is_alive():
                analysis = self._engine.analyze_position(fen)
            else:
                analysis = None

            if analysis and not self._analysis_is_legal(fen, analysis.best_move):
                logger.warning(f"Engine returned illegal move for current position: {analysis.best_move}")
                analysis = None

            result = {
                "fen": fen,
                "analysis": analysis,
                "best_move": analysis.best_move if analysis else None,
                "evaluation": analysis.evaluation if analysis else None,
                "evaluation_for_player": analysis.evaluation if analysis else None,
                "depth": analysis.depth if analysis else None,
                "mate_in": analysis.mate_in if analysis else None,
                "lines": analysis.lines if analysis else [],
                "board_region": self._resolve_board_region(),
                "board_is_flipped": bool(self._recognizer.last_board_is_flipped),
                "player_side": player_side,
            }

            self._last_analysis = result
            self._analysis_cache[fen] = result
            if len(self._analysis_cache) > 64:
                oldest = next(iter(self._analysis_cache))
                self._analysis_cache.pop(oldest, None)

            if self._tts and result["best_move"]:
                self._tts.speak_move(result["best_move"])

            return result

        except Exception as e:
            return self._analysis_failed("analysis_error", f"Analysis error: {e}", logger.error)

    def run_once(self) -> Optional[dict]:
        return self.capture_and_analyze()

    def _analysis_failed(self, code: str, message: str, log_func) -> None:
        self.last_error_code = code
        self.last_error_message = message
        log_func(message)
        return None

    def _detect_player_side(self) -> str:
        if self._player_side_mode in ("white", "black"):
            return self._player_side_mode
        return "black" if self._recognizer.last_board_is_flipped else "white"

    def _set_fen_turn(self, fen: str, player_side: str) -> str:
        board = chess.Board(fen)
        board.turn = chess.BLACK if player_side == "black" else chess.WHITE
        return board.fen()

    def _analysis_is_legal(self, fen: str, best_move: Optional[str]) -> bool:
        if not best_move or best_move == "0000":
            return False
        try:
            board = chess.Board(fen)
            move = chess.Move.from_uci(best_move)
        except ValueError:
            return False
        return move in board.legal_moves

    def _resolve_board_region(self) -> Optional[Tuple[int, int, int, int]]:
        if self.region is None:
            return None

        bbox = self._recognizer.last_board_bbox
        if bbox:
            x1, y1, x2, y2 = bbox
            width = max(0, x2 - x1)
            height = max(0, y2 - y1)
            if width > 0 and height > 0:
                return (
                    int(self.region[0] + x1),
                    int(self.region[1] + y1),
                    int(width),
                    int(height),
                )

        if self._assume_board_region:
            return tuple(int(value) for value in self.region)

        return None

    def run_loop(self):
        self._running = True
        logger.info(f"Starting analysis loop (interval: {self.update_interval}s)")

        try:
            while self._running:
                result = self.capture_and_analyze()
                if result:
                    self._print_result(result)
                else:
                    print("[!] Could not analyze position")

                time.sleep(self.update_interval)

        except KeyboardInterrupt:
            logger.info("Interrupted by user")
        finally:
            self._running = False

    def _print_result(self, result: dict):
        print("\n" + "=" * 50)
        print(f"FEN: {result['fen']}")
        side = "black" if result.get("player_side") == "black" else "white"
        print(f"Player side: {side}")

        if result["best_move"]:
            print(f"Best move: {result['best_move']}")
        else:
            print("Best move: N/A (Stockfish unavailable)")

        if result["evaluation"] is not None:
            if result["mate_in"]:
                print(f"Evaluation: M{result['mate_in']:+d}")
            else:
                sign = "+" if result["evaluation"] >= 0 else ""
                print(f"Evaluation: {sign}{result['evaluation']:.2f}")

        if result["depth"]:
            print(f"Depth: {result['depth']}")

        print("=" * 50)

    def stop(self):
        self._running = False

    def close(self):
        try:
            self._capture.close()
            if self._engine:
                self._engine.close()
            if self._tts:
                self._tts.close()
        except Exception as e:
            logger.error(f"Cleanup error: {e}")
