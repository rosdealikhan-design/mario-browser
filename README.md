# 🍄 Mario — Browser & Terminal Game

An unofficial fan-made Mario-style platformer with two versions:

- **`index.html`** — a single-file browser game (vanilla HTML/CSS/JS canvas, no dependencies)
- **`mario_terminal.py`** — the original stdlib-only terminal version (works in Termux)

> Unofficial tribute made for learning/fun. Not affiliated with Nintendo. Mario is a trademark of Nintendo.

## Play in the browser

Serve the folder and open it locally:

```bash
python3 -m http.server 8000 --bind 127.0.0.1
# then open http://127.0.0.1:8000/ in your browser
```

(Or just open `index.html` directly in a browser.)

## Play in the terminal

```bash
python3 mario_terminal.py            # interactive (needs a tty)
python3 mario_terminal.py --demo 900 # bot plays, ANSI frames to stdout
python3 mario_terminal.py --headless 3000
python3 mario_terminal.py --selftest
```

## Features

- **6 difficulties**: Peaceful (invincible — lava bounces you back, nothing can kill you), Easy, Medium, Hard, Hardcore (1 life, no checkpoints), Impossible
- **Map sizes**: Mini (70), Small (100), Medium (150), Large (210), Huge (280), and **Neverending** — an endless procedural world
- **5 levels**, each with its own map design & theme: Green Hills (rolling hills/meadows), Sunset Dunes (mesas & mover canyons), Midnight Peaks (steep peaks & towers), Ember Wastes (island-hop a lava sea), Frostbite Ridge (sky-platform chains); beating a level unlocks the next
- Goombas + Koopa/shell kicking, `?`/brick blocks, coins, mushroom power-up (smash bricks when big), springs, spikes, moving & one-way platforms, checkpoints, lava, particles, goal flag
- Animations: run cycle, jump stretch / landing squash, block bumps, spring squash, lava bubbles, drifting clouds, flag flutter, win confetti
- **Mobile-friendly**: big on-screen ◀ ▶ and hold-to-jump-higher buttons (multi-touch), portrait-fit view, fullscreen button
- Keyboard: A/D or ←/→ move · W/↑/Space jump (hold = higher) · R restart · P pause

## Structure

| File | What it is |
|---|---|
| `index.html` | The complete browser game (engine + rendering + touch controls) |
| `mario_terminal.py` | Terminal version, Python stdlib only |
