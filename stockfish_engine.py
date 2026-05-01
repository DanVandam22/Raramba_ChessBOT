"""
Stockfish engine wrapper for ChessBot
Handles communication with Stockfish executable
"""

import subprocess
import os
import logging
import time
import queue
import threading
import contextlib
from typing import Optional, List
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class EngineLine:
    """One principal variation from Stockfish."""
    move: str
    evaluation: float
    evaluation_type: str
    mate_in: Optional[int]
    depth: int
    pv: List[str]


@dataclass
class EngineAnalysis:
    """Results from Stockfish analysis."""
    best_move: str
    evaluation: float
    evaluation_type: str  # "cp" (centipawns) or "mate"
    mate_in: Optional[int]
    depth: int
    pv: List[str]  # Principal variation
    nodes: int
    nps: int  # Nodes per second
    lines: List[EngineLine]


class StockfishEngine:
    """Wrapper for Stockfish chess engine."""

    def __init__(
        self,
        executable_path: str,
        depth: int = 12,
        threads: int = 4,
        movetime_ms: int = 450,
        max_analysis_time: float = 3.0,
        uci_elo: Optional[int] = None,
        multi_pv: int = 1,
    ):
        """
        Initialize Stockfish engine.

        Args:
            executable_path: Path to stockfish.exe
            depth: Analysis depth
            threads: Number of threads to use
        """
        self.executable_path = executable_path
        self.default_depth = depth
        self.threads = threads
        self.movetime_ms = movetime_ms
        self.max_analysis_time = max_analysis_time
        self.uci_elo = uci_elo
        self.multi_pv = multi_pv
        self._process = None
        self._is_ready = False
        self._multi_pv = None
        self._stdout_queue: queue.Queue[str] = queue.Queue()
        self._stdout_thread = None
        self._stderr_thread = None

        self._start_engine()

    def _start_engine(self):
        """Start the Stockfish process."""
        try:
            if not os.path.exists(self.executable_path):
                raise FileNotFoundError(f"Stockfish not found: {self.executable_path}")

            self._process = subprocess.Popen(
                [self.executable_path],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1
            )

            self._stdout_thread = threading.Thread(
                target=self._read_stream,
                args=(self._process.stdout, self._stdout_queue),
                daemon=True,
            )
            self._stdout_thread.start()

            self._stderr_thread = threading.Thread(
                target=self._log_stderr,
                args=(self._process.stderr,),
                daemon=True,
            )
            self._stderr_thread.start()

            # Initialize UCI
            self._send("uci")

            # Set options
            self._send(f"setoption name Threads value {self.threads}")
            self._send("setoption name Hash value 256")
            self._send("setoption name UCI_ShowWDL value true")
            if self.uci_elo and self.uci_elo < 3190:
                self._send("setoption name UCI_LimitStrength value true")
                self._send(f"setoption name UCI_Elo value {self.uci_elo}")

            # Wait for UCI ready
            if not self._wait_for("uciok"):
                raise RuntimeError("Stockfish did not return uciok")

            self._send("isready")
            if not self._wait_for("readyok"):
                raise RuntimeError("Stockfish did not return readyok")

            self._is_ready = True
            logger.info(f"Stockfish engine started: {self.executable_path}")

        except FileNotFoundError as e:
            logger.error(f"Stockfish executable not found: {e}")
            raise
        except Exception as e:
            logger.error(f"Failed to start Stockfish: {e}")
            raise

    def _send(self, command: str):
        """Send command to Stockfish."""
        if self._process and self._process.stdin:
            self._process.stdin.write(command + '\n')
            self._process.stdin.flush()

    def _drain_stdout_queue(self):
        """Discard any buffered output from earlier commands."""
        while True:
            try:
                self._stdout_queue.get_nowait()
            except queue.Empty:
                break

    def _ensure_engine(self) -> bool:
        """Restart the engine if it crashed or was closed."""
        if self.is_alive() and self._is_ready:
            return True

        logger.warning("Stockfish process is not alive; restarting engine")
        self.close()
        try:
            self._stdout_queue = queue.Queue()
            self._start_engine()
            return True
        except Exception as e:
            logger.error(f"Failed to restart Stockfish: {e}")
            return False

    def _read_stream(self, stream, output_queue: "queue.Queue[str]"):
        """Continuously read lines from a process stream into a queue."""
        if stream is None:
            return

        try:
            for line in iter(stream.readline, ""):
                line = line.strip()
                if line:
                    output_queue.put(line)
        except Exception as e:
            logger.debug(f"Engine stdout reader stopped: {e}")

    def _log_stderr(self, stream):
        """Drain stderr so the process cannot block on a full error pipe."""
        if stream is None:
            return

        try:
            for line in iter(stream.readline, ""):
                line = line.strip()
                if line:
                    logger.debug(f"Stockfish stderr: {line}")
        except Exception as e:
            logger.debug(f"Engine stderr reader stopped: {e}")

    def _receive(self, timeout: float = 0.1) -> List[str]:
        """Receive response from Stockfish."""
        responses = []
        if self._process is None:
            return responses

        deadline = time.time() + timeout
        while True:
            remaining = deadline - time.time()
            if remaining <= 0 and responses:
                break

            try:
                line = self._stdout_queue.get(timeout=max(remaining, 0.01))
                responses.append(line)
            except queue.Empty:
                break

            if self._stdout_queue.empty():
                break
        return responses

    def _wait_for(self, target: str, timeout: float = 5.0) -> bool:
        """Wait for a specific response line."""
        start = time.time()
        while time.time() - start < timeout:
            if not self.is_alive():
                return False
            responses = self._receive(timeout=0.1)
            for resp in responses:
                if target in resp:
                    return True
        return False

    def analyze_position(self, fen: str, depth: Optional[int] = None,
                        multi_pv: Optional[int] = None) -> Optional[EngineAnalysis]:
        """
        Analyze a chess position.

        Args:
            fen: FEN position string
            depth: Analysis depth (uses default if None)
            multi_pv: Number of principal variations to return

        Returns:
            EngineAnalysis with best move and evaluation
        """
        if not self._ensure_engine():
            logger.error("Engine not ready")
            return None

        depth = depth or self.default_depth
        multi_pv = multi_pv or self.multi_pv

        try:
            self._drain_stdout_queue()

            # Set position
            self._send(f"position fen {fen}")

            # Request analysis
            if self._multi_pv != multi_pv:
                self._send(f"setoption name MultiPV value {multi_pv}")
                self._multi_pv = multi_pv
            self._send(f"go movetime {self._analysis_movetime(depth)}")

            # Collect analysis results
            best_line = ""
            evaluation = 0.0
            eval_type = "cp"
            mate_in = None
            current_depth = 0
            nodes = 0
            nps = 0
            pv_lines = {}

            start = time.time()
            while True:
                if not self.is_alive():
                    logger.warning("Stockfish process exited during analysis")
                    self.close()
                    return None

                responses = self._receive(timeout=0.05)

                for resp in responses:
                    # Best move response
                    if resp.startswith("bestmove"):
                        parts = resp.split()
                        if len(parts) >= 2:
                            best_move = parts[1]
                            return EngineAnalysis(
                                best_move=best_move,
                                evaluation=evaluation,
                                evaluation_type=eval_type,
                                mate_in=mate_in,
                                depth=current_depth,
                                pv=best_line.split() if best_line else [],
                                nodes=nodes,
                                nps=nps,
                                lines=self._build_engine_lines(pv_lines, best_move, evaluation, eval_type, mate_in, current_depth, best_line),
                            )

                    # Parse info lines
                    if resp.startswith("info") and "pv" in resp:
                        parts = resp.split()
                        pv_number = 1
                        multipv_idx = parts.index("multipv") if "multipv" in parts else -1
                        if multipv_idx != -1 and multipv_idx + 1 < len(parts):
                            pv_number = int(parts[multipv_idx + 1])

                        line_depth = current_depth
                        line_eval = evaluation
                        line_eval_type = eval_type
                        line_mate_in = mate_in
                        line_pv = ""

                        depth_idx = parts.index("depth") if "depth" in parts else -1
                        if depth_idx != -1 and depth_idx + 1 < len(parts):
                            current_depth = int(parts[depth_idx + 1])
                            line_depth = current_depth

                        # Score evaluation
                        score_idx = parts.index("score") if "score" in parts else -1
                        if score_idx != -1 and score_idx + 2 < len(parts):
                            score_type = parts[score_idx + 1]
                            if score_type == "cp":
                                line_eval_type = "cp"
                                line_eval = int(parts[score_idx + 2]) / 100.0
                                line_mate_in = None
                            elif score_type == "mate":
                                line_eval_type = "mate"
                                line_mate_in = int(parts[score_idx + 2])

                            if pv_number == 1:
                                eval_type = line_eval_type
                                evaluation = line_eval
                                mate_in = line_mate_in

                        # Nodes per second
                        nps_idx = parts.index("nps") if "nps" in parts else -1
                        if nps_idx != -1 and nps_idx + 1 < len(parts):
                            nps = int(parts[nps_idx + 1])

                        # Principal variation
                        pv_idx = parts.index("pv") if "pv" in parts else -1
                        if pv_idx != -1:
                            line_pv = ' '.join(parts[pv_idx + 1:])
                            if pv_number == 1:
                                best_line = line_pv

                        if line_pv:
                            pv_parts = line_pv.split()
                            pv_lines[pv_number] = EngineLine(
                                move=pv_parts[0],
                                evaluation=line_eval,
                                evaluation_type=line_eval_type,
                                mate_in=line_mate_in,
                                depth=line_depth,
                                pv=pv_parts,
                            )

                # Timeout after reasonable time
                if time.time() - start > self.max_analysis_time:
                    logger.warning("Analysis timeout")
                    with contextlib.suppress(Exception):
                        self._send("stop")
                    self.close()
                    return None

        except Exception as e:
            logger.error(f"Analysis error: {e}")
            self.close()
            return None

    def get_best_move(self, fen: str, depth: Optional[int] = None) -> Optional[str]:
        """Get only the best move (faster)."""
        analysis = self.analyze_position(fen, depth)
        return analysis.best_move if analysis else None

    def _build_engine_lines(
        self,
        pv_lines: dict,
        best_move: str,
        evaluation: float,
        eval_type: str,
        mate_in: Optional[int],
        depth: int,
        best_line: str,
    ) -> List[EngineLine]:
        lines = [pv_lines[key] for key in sorted(pv_lines)]
        if not lines and best_move and best_move != "0000":
            pv = best_line.split() if best_line else [best_move]
            lines = [EngineLine(best_move, evaluation, eval_type, mate_in, depth, pv)]
        return lines

    def _analysis_movetime(self, depth: int) -> int:
        if self.movetime_ms > 0:
            return self.movetime_ms
        return max(depth * 80, 300)

    def stop_analysis(self):
        """Stop ongoing analysis."""
        if self._process and self._process.stdin:
            self._send("stop")

    def is_alive(self) -> bool:
        """Check if engine process is running."""
        return self._process is not None and self._process.poll() is None

    def close(self):
        """Shutdown the engine."""
        try:
            process = self._process
            if process:
                with contextlib.suppress(Exception):
                    self._send("quit")
                with contextlib.suppress(Exception):
                    process.wait(timeout=2)
                with contextlib.suppress(Exception):
                    if process.poll() is None:
                        process.kill()
                for stream_name in ("stdin", "stdout", "stderr"):
                    with contextlib.suppress(Exception):
                        stream = getattr(process, stream_name, None)
                        if stream is not None:
                            stream.close()
                self._process = None
                self._is_ready = False
                self._drain_stdout_queue()
                logger.info("Stockfish engine closed")
        except Exception as e:
            logger.error(f"Error closing engine: {e}")


def find_stockfish(project_root: str) -> Optional[str]:
    """
    Find Stockfish executable in common locations.

    Args:
        project_root: Project root directory to search

    Returns:
        Path to stockfish.exe or None
    """
    candidates = [
        os.path.join(project_root, "stockfish.exe"),
        os.path.join(project_root, "stockfish", "stockfish.exe"),
        os.path.join(project_root, "bin", "stockfish.exe"),
        os.path.join(os.path.expanduser("~"), "stockfish.exe"),
    ]

    for path in candidates:
        if os.path.exists(path):
            logger.info(f"Found Stockfish: {path}")
            return path

    # Also check PATH
    for name in ["stockfish.exe", "stockfish"]:
        path = which(name)
        if path:
            return path

    return None


def which(program: str) -> Optional[str]:
    """Find executable in PATH (Windows compatible)."""
    import shutil
    return shutil.which(program)


def create_engine(config: dict) -> Optional[StockfishEngine]:
    """
    Factory function to create Stockfish engine from config.

    Args:
        config: Dictionary with executable, depth, threads keys

    Returns:
        Configured engine or None if failed
    """
    project_root = os.path.dirname(os.path.abspath(__file__))

    # Determine executable path
    executable = config.get("executable_name", "stockfish.exe")
    if not os.path.isabs(executable):
        executable = os.path.join(project_root, executable)

    depth = config.get("default_depth", 12)
    threads = config.get("threads", 4)
    movetime_ms = config.get("movetime_ms", 450)
    max_analysis_time = config.get("max_analysis_time", 3.0)
    uci_elo = config.get("uci_elo")
    multi_pv = config.get("multi_pv", 1)

    try:
        return StockfishEngine(executable, depth, threads, movetime_ms, max_analysis_time, uci_elo, multi_pv)
    except Exception as e:
        logger.error(f"Failed to create engine: {e}")
        return None
