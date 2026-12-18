"""Generate an original background track for the reel (no samples, no copyright).
Timed to the reel scenes: build-up, tension when zone A is killed, release on failover."""
import math, random, struct, wave, sys

SR = 44100
DUR = float(sys.argv[2]) if len(sys.argv) > 2 else 30.4
N = int(SR * DUR)
L = [0.0] * N
random.seed(7)

BEAT = 0.5          # 120 BPM
KILL = 22.15        # zone A goes down
ATTACK = 20.15      # red button layer starts
FAIL = 24.55        # failover scene
OUTRO = 28.95

def add(t0, samples, gain=1.0):
    i0 = int(t0 * SR)
    for k, v in enumerate(samples):
        if 0 <= i0 + k < N:
            L[i0 + k] += v * gain

def note(f, dur, kind="pad"):
    n = int(dur * SR); out = []
    for k in range(n):
        t = k / SR
        if kind == "pad":
            env = min(1, t / 0.35) * min(1, (dur - t) / 0.4)
            v = sum(math.sin(2 * math.pi * f * h * t + h) / h for h in (1, 2, 3)) * 0.33
        elif kind == "pluck":
            env = math.exp(-t * 14)
            v = math.sin(2 * math.pi * f * t) + 0.3 * math.sin(4 * math.pi * f * t)
        out.append(v * env)
    return out

def kick():
    n = int(0.35 * SR); ph = 0; out = []
    for k in range(n):
        t = k / SR; f = 45 + 110 * math.exp(-t * 30); ph += 2 * math.pi * f / SR
        out.append(math.sin(ph) * math.exp(-t * 9))
    return out

def hat():
    return [(random.random() * 2 - 1) * math.exp(-k / SR * 60) for k in range(int(0.06 * SR))]

def boom():
    n = int(2.0 * SR); ph = 0; out = []
    for k in range(n):
        t = k / SR; f = 32 + 60 * math.exp(-t * 6); ph += 2 * math.pi * f / SR
        out.append(math.sin(ph) * math.exp(-t * 1.6) + (random.random() * 2 - 1) * 0.5 * math.exp(-t * 5))
    return out

def riser(t0, t1):
    n = int((t1 - t0) * SR); out = []; prev = 0
    for k in range(n):
        x = k / n; a = 0.02 + 0.4 * x * x          # filter opens up
        prev += a * ((random.random() * 2 - 1) - prev)
        out.append(prev * x * 1.4)
    add(t0, out, 0.12)

# chords (A minor feel), 2 s each
CALM = [(220.0, 261.6, 329.6), (174.6, 220.0, 261.6), (261.6, 329.6, 392.0), (196.0, 246.9, 293.7)]
TENSE = [(146.8, 174.6, 220.0), (164.8, 207.7, 246.9)]           # Dm, E
BRIGHT = [(261.6, 329.6, 392.0), (174.6, 220.0, 261.6), (196.0, 246.9, 293.7), (261.6, 329.6, 392.0)]

t = 0.0; i = 0
while t < DUR:
    if t < ATTACK: ch = CALM[i % 4]
    elif t < FAIL: ch = TENSE[i % 2]
    else: ch = BRIGHT[i % 4]
    for f in ch: add(t, note(f / 2, 2.05), 0.10)
    # arpeggio from layer 3 on, not during the hit
    if 9 <= t < KILL or FAIL <= t < OUTRO:
        for s in range(8):
            add(t + s * 0.25, note(ch[s % 3] * 2, 0.24, "pluck"), 0.06)
    t += 2.0; i += 1

b = 2.6
while b < DUR - 1.5:
    muffled = False
    if not muffled and b < OUTRO + 2:
        add(b, kick(), 0.55)
    if 9 <= b < KILL or FAIL <= b < OUTRO:
        add(b + BEAT / 2, hat(), 0.12)
    b += BEAT

# no riser
# no hit: the music stays flat and quiet

# muffle (low pass) while zone A is down, then open up on failover
prev = 0.0
for k in range(N):
    tt = k / SR
    pass

# fade in/out and normalise
for k in range(N):
    tt = k / SR
    L[k] *= min(1, tt / 0.4) * min(1, (DUR - tt) / 1.8)
L = [math.tanh(v * 2.2) for v in L]  # soft limiter: no part sticks out
peak = max(abs(v) for v in L) or 1
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(b"".join(struct.pack("<h", int(v / peak * 0.7 * 32767)) for v in L))
print("ok", sys.argv[1])
