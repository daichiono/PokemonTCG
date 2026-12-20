"""Generate simple original geometric app icons from the dashboard's brand palette."""
from pathlib import Path
import math, struct, zlib

output = Path("PokeTCGDashboard/public")
output.mkdir(parents=True, exist_ok=True)
def chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff)

def pixel(x, y):
    background = (21, 63, 57)
    light = (182, 219, 157)
    radius = math.hypot(x - .5, y - .5)
    if radius < .295 and (y >= .5 or radius > .255):
        return light
    if abs(y - .5) < .014 and abs(x - .5) < .283:
        return light
    return background

for size, name in [(192, "icon-192.png"), (512, "icon-512.png"), (512, "icon-maskable.png"), (180, "apple-touch-icon.png")]:
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            samples = [pixel((x + dx) / size, (y + dy) / size) for dx in (.25, .75) for dy in (.25, .75)]
            raw.extend(round(sum(s[c] for s in samples) / 4) for c in range(3))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    (output / name).write_bytes(png)
