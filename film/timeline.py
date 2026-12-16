"""One clock for picture and sound. All times in seconds."""

FPS = 24
DUR = 15.0
W, H = 720, 1280
GY = 900  # ground line (base px)

# Crawl: snail inches forward in cycles; head moves in first half, tail in second.
CRAWL_START = 0.6
CYCLE = 1.2
N_CYCLES = 7
CRAWL_END = CRAWL_START + CYCLE * N_CYCLES  # 9.0
STEP = 35.0
TAIL_X0 = 60.0
BODY_L = 190.0

BERRY_X = 600.0

T_MOUTH = 9.3      # snail opens mouth, leans in
T_TWITCH = 10.0    # berry twitches (tick)
T_OPEN = 10.3      # shell splits, leaf slides off
T_BUZZ = 10.5      # wings start
T_RECOIL = 10.4    # snail recoils
T_LIFT = 10.8      # ladybug lifts off
T_LAND = 12.6      # lands on shell (boing)
T_SMILE = 13.0
T_FADE = 14.2

# Squish sound/pose happens at the start of each head push.
SQUISH_TIMES = [CRAWL_START + i * CYCLE for i in range(N_CYCLES)]
