# ChessBot

Desktop chess assistant that finds a board on screen, converts it to FEN with a local ML model, and analyzes the position with Stockfish.

## Setup

```bash
pip install -r requirements.txt
python main.py
```

Keep `stockfish.exe` in the project root. The Image-to-FEN model weights live in `third_party/Image-to-FEN-Converter/models`.

## Usage

Run `python main.py`, use `Новая партия` or `Анализ позиции`, and ChessBot will search the screen for a chess board. Use `Настройки` if you want to select a fixed board region, enable auto-update, or show the overlay.

## Runtime Files

- `main.py` - PySide6 application entry point
- `pyside_ui.py` - PySide6 GUI, pages, styling, and analysis worker thread
- `core.py` - analysis application flow
- `image_to_fen_backend.py` - local ML inference for screenshot-to-FEN
- `board_recognition.py` - thin recognition wrapper and FEN validation
- `stockfish_engine.py` - Stockfish UCI wrapper
- `screen_capture.py` - screenshot capture and region selection
- `display_overlay.py` - optional analysis overlay and text-to-speech
- `config.py` - default configuration
