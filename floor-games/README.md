# Floor projector games

## Neon Lanes (`neon-lanes.html`)

A jump-and-dodge running game projected onto the floor. The player stands at the glowing ring,
steps left/right to switch between 3 lanes, jumps over striped bars, dodges red blocks and collects coins.
A webcam watches the player's body (MediaPipe pose detection, runs in the browser) so no controller is needed.

### What you need
- A small projector (brighter is better; 300+ ANSI lumens works in a dim room)
- A laptop running **Chrome**, connected to the projector
- A webcam (the laptop's built-in one works if it can see the player's whole body)
- Internet the first time (the pose model loads from a CDN)

### Setup
1. **Projector:** point it at the floor. The best spot is high up (on a shelf, a tripod, or a ceiling mount) and angled down,
   so the picture lands on the floor *in front of* the player and their body doesn't block it.
   About 1.5 × 2.5 m of floor is ideal. Use the projector's keystone setting to square the image up.
2. **Orientation:** the bottom of the screen (where the ring is) should be the end the player stands on.
   If it's upside down, press **R** (or tick "Flip projection 180°").
3. **Camera:** put it at the far end of the lanes, facing the player, low (about knee to waist height),
   so it sees the player from head to feet.
4. **Run it:** open a terminal in this folder and run `python3 -m http.server 8000`, then open
   `http://localhost:8000/neon-lanes.html` in Chrome. (Opening the file directly also works in Chrome on most systems.)
   Drag the window onto the projector's display and press **F** for fullscreen.
5. Click **Play with camera**. The player stands in the middle lane until it calibrates (about 1.5 s), then the countdown starts.

### Tuning
| Key | What it does |
|---|---|
| `M` | Mirror camera: press if stepping left moves you right |
| `[` / `]` | How far you must step to change lane (smaller for little kids) |
| `V` | Show a small camera preview with the detected body points |
| `R` | Flip the projection 180° |
| `F` | Fullscreen |
| `Esc` | Back to the menu |

Keyboard play (`←`/`→` move, `Space` jump) works without a camera for testing.

### Safety
Clear the play area of furniture and toys, use it on a non-slip floor (no rugs that slide, no socks on wood),
and keep cables out of the jumping zone.
