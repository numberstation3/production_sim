# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "opencv-python-headless"]
# ///
"""Put the tray to many places and compare what pick.py finds with the true poses."""

import json
import math
import random
import urllib.request

from pick import boards

OBJECTS = "http://localhost:8000/api/objects"
TRAY, PARTS = 40, range(41, 47)  # numbers in the demo cell
PLACES = 50


def pose(number, to=0):
    """True pose of an object relative to another one, 0 = world."""
    return json.loads(urllib.request.urlopen(f"{OBJECTS}/{number}/pose?to={to}").read())


def move(number, new):
    data = json.dumps({"pose": new}).encode()
    head = {"Content-Type": "application/json"}
    urllib.request.urlopen(urllib.request.Request(f"{OBJECTS}/{number}", data, head, method="PATCH"))


start = pose(TRAY, to=1)  # relative to the table that carries it
errors, missing = [], 0
try:
    for _ in range(PLACES):
        shift = {k: start[k] + random.uniform(-6, 6) for k in ("x", "y")}
        move(TRAY, start | shift | {"u": random.uniform(-3, 3)})
        found = boards()
        for number in PARTS:
            true = pose(number)
            near = [(math.dist((x, y), (true["x"], true["y"])), abs(u - true["u"])) for x, y, u in found]
            if near and min(near)[0] < 5:
                errors.append(min(near))
            else:
                missing += 1
finally:
    move(TRAY, start)

print(f"{PLACES} Lagen, {len(errors)} Platinen gefunden, {missing} nicht")
if errors:
    way, turn = zip(*errors, strict=True)
    mean = sum(way) / len(way)
    print(f"Abweichung im Mittel {mean:.3f} mm, höchstens {max(way):.3f} mm und {max(turn):.2f}°")
