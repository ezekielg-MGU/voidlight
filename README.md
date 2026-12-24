# VOIDLIGHT

A neon arena survival shooter. Fully offline, single file, no install.

**[Download Voidlight.exe](../../releases/latest/download/Voidlight.exe)** (Windows) and double-click it.
Windows SmartScreen may warn because the exe is unsigned: click *More info* -> *Run anyway*.

## Controls
- **WASD / arrows**: move
- **Mouse**: aim, **left click**: shoot (hold)
- **Space / right click**: dash (you're invincible while dashing)
- **P / Esc**: pause, **F11**: fullscreen

Chain kills quickly to build up to an x8 score multiplier. Enemies blink in before they spawn.
Power-ups: **T** triple shot, **R** rapid fire, **S** shield. Your best score is saved locally.

## Run from source
```
pip install pygame-ce
python voidlight.py            # play
python voidlight.py --selftest # headless smoke test
```
Build the exe: `pip install pyinstaller` then `pyinstaller --onefile --windowed --name Voidlight voidlight.py`
