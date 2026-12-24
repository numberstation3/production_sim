# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "opencv-python-headless"]
# ///
"""Find the circuit boards of the demo cell in a camera picture, see docs/08_kameras.md."""

import json
import urllib.request

import cv2
import numpy as np

CAMERA = "http://localhost:8101"
HEIGHT = 814.6  # top of the boards in the world in mm


def load(name):
    return urllib.request.urlopen(f"{CAMERA}/{name}").read()


def to_world(pixels, info):
    """Points in the picture -> points in the plane Z = HEIGHT."""
    pixels = np.array(pixels, float).reshape(-1, 1, 2)
    matrix, distortion = np.array(info["camera_matrix"]), np.array(info["distortion"])
    camera = np.array(info["pose"]["matrix"])  # pose of the camera in the world
    straight = cv2.undistortPoints(pixels, matrix, distortion)[:, 0]
    rays = np.column_stack([straight, np.ones(len(straight))]) @ camera[:3, :3].T
    way = (HEIGHT - camera[2, 3]) / rays[:, 2]
    return camera[:3, 3] + rays * way[:, None]


def boards():
    """Middle and angle (x, y, u) of all boards that are completely in the picture."""
    info = json.loads(load("info.json"))
    picture = cv2.imdecode(np.frombuffer(load("image.png"), np.uint8), cv2.IMREAD_COLOR)
    green = cv2.inRange(cv2.cvtColor(picture, cv2.COLOR_BGR2HSV), (60, 90, 40), (95, 255, 255))
    result = []
    for contour in cv2.findContours(green, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
        x, y, w, h = cv2.boundingRect(contour)
        inside = x > 0 and y > 0 and x + w < info["width"] and y + h < info["height"]
        if cv2.contourArea(contour) > 20_000 and inside:
            outline = to_world(contour, info)[:, :2].astype(np.float32)
            (x, y), (long, short), angle = cv2.minAreaRect(outline)
            if long < short:
                angle += 90
            result.append((x, y, (angle + 90) % 180 - 90))
    return result


if __name__ == "__main__":
    for x, y, u in boards():
        print(f"X {x:7.2f}   Y {y:7.2f}   U {u:6.2f}°")
