"""Virtual cameras: lens, pictures, packets of the stream, network and process."""

import asyncio
import contextlib
import io
import json
import socket
import struct
import threading
import time
import urllib.error
import urllib.request
from itertools import pairwise

import numpy as np
import pytest
import uvicorn
from helpers import box, obj
from PIL import Image

from prodsim import frames
from prodsim.camera import lens, rtp
from prodsim.camera.process import CameraProcess
from prodsim.camera.render import Renderer
from prodsim.camera.station import Station
from prodsim.model import Camera, Geometry
from prodsim.motion import EXISTS, Motion
from prodsim.project import Workspace
from prodsim.server import create_app

# a usual lens, from a calibration
REAL = Camera(fx=1700, fy=1690, cx=731, cy=529, distortion=(-0.21, 0.12, 0.0008, -0.0006, 0.03))


# ---------------------------------------------------------------------- lens


def test_lens_like_opencv():
    points = np.array([[0, 0, 500], [120, -80, 500], [-150, 100, 480], [140, 110, 430]])
    # cv2.projectPoints of OpenCV 5.1
    pixels = [[731, 529], [1131.9106, 263.3547], [213.6535, 871.9642], [1266.4323, 947.5905]]
    assert np.allclose(lens.project(REAL, points), pixels, atol=1e-4)


def test_way_back_through_the_lens():
    u, v = np.meshgrid(np.linspace(-0.5, 1439.5, 13), np.linspace(-0.5, 1079.5, 11))
    pixels = np.stack([u, v], axis=-1)
    rays = lens.rays(REAL, pixels)
    assert np.allclose(lens.project(REAL, rays * 700), pixels, atol=1e-6)
    x0, y0, x1, y1 = lens.field(REAL)
    assert np.allclose(rays[..., :2].min(axis=(0, 1)), (x0, y0), atol=1e-3)
    assert np.allclose(rays[..., :2].max(axis=(0, 1)), (x1, y1), atol=1e-3)


@pytest.mark.parametrize("distortion", [(-3, 0, 0, 0, 0), (0, -30, 0, 0, 0), (0, 0, 1.5, 0, 0)])
def test_impossible_distortion(distortion):
    lens.check(REAL)
    with pytest.raises(ValueError, match="faltet sich das Bild"):
        lens.check(Camera(distortion=distortion))


# ---------------------------------------------------------------------- pictures


@pytest.fixture(scope="module")
def renderer():
    try:
        return Renderer()
    except Exception as e:
        pytest.skip(f"no OpenGL: {e}")


def picture(renderer, camera, *objects, gone=()):
    """All objects stand in the world, without parents."""
    renderer.show([camera, *objects], {})
    table = np.zeros(20, Motion().table.dtype)
    for o in (camera, *objects):
        table["flags"][o.id] = 0 if o.id in gone else EXISTS
        table["pos"][o.id] = o.pose.mat()[:3, 3]
        table["quat"][o.id] = frames.quaternions(o.pose.mat()[None])[0]
    return renderer.picture(camera, table).astype(float)


def plate(i, size, at, color, turn=(0, 0, 0)):
    return obj(i, at=at, turn=turn, geometry=Geometry(type="box", size=size, color=color))


@pytest.mark.parametrize("settings", [Camera(fx=1700, fy=1700), REAL])
def test_bodies_appear_where_the_lens_puts_them(renderer, settings):
    camera = obj(1, at=(30, -20, 520), turn=(8, -5, 170), camera=settings)
    places = [(-90, 0, 0), (80, 40, 0), (0, 0, 40), (90, -100, 20), (-60, 30, 10)]
    marks = [plate(k + 3, (4, 4, 0.01), p, "#ffffff") for k, p in enumerate(places)]
    image = picture(renderer, camera, plate(2, (900, 900, 1), (0, 0, -2), "#000000"), *marks)
    assert image.shape == (1080, 1440, 3)
    v, u = np.mgrid[:1080, :1440]
    to_camera = frames.inv(camera.pose.mat())
    for x, y, z in places:
        expected = lens.project(settings, (to_camera @ (x, y, z + 0.01, 1))[:3])
        near = np.hypot(u - expected[0], v - expected[1]) < 20
        weight = np.clip(image.mean(axis=2) - 100, 0, None) * near
        found = (weight * u).sum() / weight.sum(), (weight * v).sum() / weight.sum()
        assert np.allclose(found, expected, atol=0.1), (x, y, z)


def test_what_a_camera_sees(renderer):
    small = {"width": 320, "height": 240, "fx": 300, "fy": 300, "cx": 159.5, "cy": 119.5}
    camera = obj(1, at=(0, 0, 500), turn=(0, 0, 180), geometry=box(50, 50, 50), camera=Camera(**small))
    red = plate(2, (100, 100, 10), (0, 0, 0), "#ff0000")
    image = picture(renderer, camera, red)
    middle = image[110:130, 150:170].mean(axis=(0, 1))
    assert middle[0] > 150 > 3 * middle[1]  # it looks through its own body
    empty = picture(renderer, camera, red, gone=[2])
    middle = empty[110:130, 150:170].mean(axis=(0, 1))
    assert middle[0] < 1.05 * middle[1]  # a part that is not there
    grey = picture(renderer, camera.model_copy(update={"camera": Camera(**small, mono=True)}), red)
    assert grey.shape == (240, 320)
    noisy = picture(renderer, camera.model_copy(update={"camera": Camera(**small, mono=True, noise=5)}), red)
    assert 4.5 < (noisy - grey)[110:130, 150:170].std() < 5.5


def test_shadow_lies_on_the_side_away_from_the_sun(renderer):
    """The sun stands at +X, -Y. The picture shows +X on the right and +Y at the top."""
    camera = obj(1, at=(0, 0, 2000), turn=(0, 0, 180), camera=Camera(mono=True))
    image = picture(renderer, camera, plate(2, (40, 40, 200), (0, 0, 0), "#808080"))
    around = [image[540 + v, 720 + u] for u, v in ((-50, -75), (50, -75), (50, 75), (-50, 75))]
    assert around[0] < 0.8 * min(around[1:])


# ---------------------------------------------------------------------- stream


def jpeg(width=1440, height=1080, seed=0):
    image = np.random.default_rng(seed).integers(0, 255, (height // 8, width // 8, 3), np.uint8)
    out = io.BytesIO()
    Image.fromarray(image).resize((width, height)).save(out, "JPEG", quality=95, subsampling="4:2:0")
    return out.getvalue()


def receive(packets):
    """JPEG file from the packets of a picture, built like a receiver does it: RFC 2435, chapter 3 and B."""
    data = b""
    for k, p in enumerate(packets):
        first, second, number, stamp, source = struct.unpack_from(">BBHII", p)
        assert (first, second & 127, second >> 7) == (0x80, 26, k == len(packets) - 1)
        assert (number - k) % 2**16 == struct.unpack_from(">H", packets[0], 2)[0]
        assert (stamp, source) == struct.unpack_from(">II", packets[0], 4)
        at, kind, q, width, height = int.from_bytes(p[13:16]), *p[16:20]
        assert (p[12], at, kind, q) == (0, len(data), 1, 255)
        body = p[20:]
        if k == 0:
            assert body[:4] == b"\0\0\0\x80"  # two tables of 64 bytes
            tables, body = body[4:132], body[132:]
        data += body
    segments = b"".join(b"\xff\xdb\0\x43" + bytes([k]) + tables[64 * k : 64 * k + 64] for k in (0, 1))
    segments += b"\xff\xc0\0\x11\x08" + struct.pack(">HH", height * 8, width * 8)
    segments += bytes([3, 1, 0x22, 0, 2, 0x11, 1, 3, 0x11, 1])
    usual = jpeg(16, 16)  # every JPEG file without optimization has the same Huffman tables
    segments += usual[usual.index(b"\xff\xc4") : usual.index(b"\xff\xda")]
    return b"\xff\xd8" + segments + b"\xff\xda\0\x0c\3\1\0\2\x11\3\x11\0\x3f\0" + data


def test_packets_of_a_picture():
    packer = rtp.Packer()
    packer.number = 65530  # it starts again at 0
    for seed in (1, 2):
        file = jpeg(seed=seed)
        packets = packer.pack(file, 12.5)
        assert len(packets) > 50
        pixels = [np.asarray(Image.open(io.BytesIO(f))) for f in (receive(packets), file)]
        assert np.array_equal(*pixels)


def test_large_pictures_have_their_size_in_the_description():
    assert rtp.Packer().pack(jpeg(2048, 1024), 0)[0][18:20] == b"\0\0"
    assert rtp.Packer().pack(jpeg(2040, 1024), 0)[0][18:20] == bytes([255, 128])


# ---------------------------------------------------------------------- network


class Pictures:
    """Instead of the studio: counts the pictures."""

    problem = ""

    def __init__(self):
        self.count = 0
        self.files = {}

    async def film(self, camera):
        self.count += 1
        self.files[self.count] = jpeg(64, 64, self.count)
        return self.files[self.count]

    async def still(self, camera, kind):
        if kind == "bmp":
            raise RuntimeError("Die Szene ist noch nicht geladen")
        return b"a picture"

    def info(self, camera):
        return {"name": camera.name}


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


def with_station(scenario, port=None, wait=True):
    """Run scenario(port, pictures, station) with a camera in the network."""
    port = port or free_port()

    async def run():
        pictures = Pictures()
        station = Station(obj(1, "Kamera <1>", camera=Camera(port=port, fps=60)), pictures)
        station.open("127.0.0.1")
        try:
            async with asyncio.timeout(10):
                while wait and await http(port, "/info.json") is None:
                    await asyncio.sleep(0.01)
                await scenario(port, pictures, station)
        finally:
            await station.close()

    asyncio.run(run())


async def http(port, target, method="GET"):
    """Code, type and body of the answer, None if nobody listens."""
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", port, limit=1 << 20)
    except OSError:
        return None
    writer.write(f"{method} {target} HTTP/1.1\r\nHost: zelle:{port}\r\n\r\n".encode())
    head, _, body = (await reader.read()).partition(b"\r\n\r\n")
    writer.close()
    lines = head.decode().split("\r\n")
    headers = dict(line.split(": ", 1) for line in lines[1:])
    assert method == "HEAD" or int(headers["Content-Length"]) == len(body)
    return int(lines[0].split()[1]), headers["Content-Type"], body


def test_pages_of_a_camera():
    async def scenario(port, pictures, _):
        code, kind, body = await http(port, "/")
        assert (code, kind) == (200, "text/html; charset=utf-8")
        page = body.decode()
        assert "Kamera &lt;1&gt;" in page and f"rtsp://zelle:{port}/" in page and "1440 × 1080" in page
        assert json.loads((await http(port, "/info.json"))[2]) == {"name": "Kamera <1>"}
        assert await http(port, "/image.png") == (200, "image/png", b"a picture")
        assert (await http(port, "/image.jpg"))[1] == "image/jpeg"
        code, _, body = await http(port, "/image.bmp")
        assert (code, body.decode()) == (503, "Die Szene ist noch nicht geladen")
        assert [(await http(port, x))[0] for x in ("/image.gif", "/nix")] == [404, 404]
        assert (await http(port, "/", "POST"))[0] == 405
        assert (await http(port, "/", "HEAD"))[2] == b""
        assert pictures.count == 0  # nobody watches

    with_station(scenario)


async def next_part(reader):
    """Next picture of a multipart stream."""
    assert await reader.readline() == b"--picture\r\n"
    assert await reader.readline() == b"Content-Type: image/jpeg\r\n"
    size = int((await reader.readline()).split()[1])
    body = await reader.readexactly(size + 4)
    assert body[:2] == b"\r\n" == body[-2:]
    return body[2:-2]


def test_stream_over_http():
    async def scenario(port, pictures, station):
        async def watch(target):
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(f"GET {target} HTTP/1.1\r\n\r\n".encode())
            assert b"multipart/x-mixed-replace; boundary=picture" in await reader.readuntil(b"\r\n\r\n")
            return reader, writer

        one, other = await watch("/stream.mjpg"), await watch("/stream.mjpg?fps=10")
        many = [await next_part(one[0]) for _ in range(20)]
        numbers = {file: n for n, file in pictures.files.items()}
        shown = [numbers[file] for file in many]
        assert shown == list(range(shown[0], shown[0] + 20))  # every picture once, in their order
        few = [numbers[await next_part(other[0])] for _ in range(3)]
        assert all(b - a in (5, 6, 7) for a, b in pairwise(few))
        assert 20 <= station.status()["fps"] <= 61
        for _, writer in (one, other):
            writer.close()
        await asyncio.sleep(0.5)  # it notices this with the next picture for them
        count = pictures.count
        await asyncio.sleep(0.1)
        assert pictures.count == count  # no pictures without viewers
        await watch("/stream.mjpg")
        await asyncio.sleep(0.1)
        assert pictures.count > count

    with_station(scenario)


def test_stream_over_rtsp():
    async def scenario(port, pictures, _):
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        url, number = f"rtsp://zelle:{port}", 0

        async def ask(method, target="/", **headers):
            nonlocal number
            number += 1
            lines = [f"{method} {url}{target} RTSP/1.0", f"CSeq: {number}"]
            lines += [f"{k}: {v}" for k, v in headers.items()]
            writer.write("\r\n".join([*lines, "", ""]).encode())
            while (first := await reader.readexactly(1)) == b"$":  # pictures in between
                await reader.readexactly(int.from_bytes((await reader.readexactly(3))[1:]))
            head = (first + await reader.readuntil(b"\r\n\r\n")).decode().split("\r\n")
            answer = dict(line.split(": ", 1) for line in head[1:] if line)
            assert answer["CSeq"] == str(number)
            body = await reader.readexactly(int(answer.get("Content-Length", 0)))
            return int(head[0].split()[1]), answer, body.decode()

        assert "PLAY" in (await ask("OPTIONS"))[1]["Public"]
        code, answer, text = await ask("DESCRIBE", Accept="application/sdp")
        assert (code, answer["Content-Base"]) == (200, f"{url}/")
        assert "m=video 0 RTP/AVP 26\r\n" in text and "x-dimensions" not in text
        udp = "RTP/AVP;unicast;client_port=5000-5001"
        assert (await ask("SETUP", "/track0", Transport=udp))[0] == 461
        tcp = "RTP/AVP/TCP;unicast;interleaved=2-3"
        code, answer, _ = await ask("SETUP", "/track0", Transport=f"{udp},{tcp}")
        assert (code, answer["Transport"]) == (200, tcp)
        assert (await ask("ANNOUNCE"))[0] == 501
        assert (await ask("PLAY"))[0] == 200
        for _ in range(3):
            packets = []
            while not packets or packets[-1][1] < 128:  # the last one has the mark
                sign, channel, size = struct.unpack(">ccH", await reader.readexactly(4))
                assert (sign, channel) == (b"$", b"\2")
                packets.append(await reader.readexactly(size))
            shown = np.asarray(Image.open(io.BytesIO(receive(packets))))
            taken = [np.asarray(Image.open(io.BytesIO(f))) for f in pictures.files.values()]
            assert any(np.array_equal(shown, t) for t in taken)
        writer.write(b"$\3\0\4abcd")  # a report about the reception
        assert (await ask("GET_PARAMETER"))[0] == 200
        assert (await ask("TEARDOWN"))[0] == 200
        assert await reader.read() == b""

    with_station(scenario)


@pytest.mark.parametrize("steps", range(6))
def test_visitor_who_comes_while_a_camera_closes(steps):
    """He must get an answer or the end of the connection, but not wait for ever."""

    async def scenario(port, _, station):
        with socket.create_connection(("127.0.0.1", port)) as visitor:
            visitor.sendall(b"GET /info.json HTTP/1.1\r\n\r\n")
            for _ in range(steps):  # of the event loop
                await asyncio.sleep(0)
            await station.close()
            visitor.settimeout(1)
            with contextlib.suppress(ConnectionResetError):
                await asyncio.to_thread(visitor.recv, 1000)

    with_station(scenario)


def test_port_in_use(monkeypatch):
    monkeypatch.setattr("prodsim.camera.station.RETRY", 0.05)
    other = socket.create_server(("127.0.0.1", 0))
    port = other.getsockname()[1]

    async def scenario(port, _, station):
        while not station.error:
            await asyncio.sleep(0.01)
        assert station.status()["error"] == (
            f"Der Port {port} lässt sich nicht öffnen, ein anderes Programm benutzt ihn"
        )
        other.close()
        while station.error:
            await asyncio.sleep(0.01)
        assert (await http(port, "/info.json"))[0] == 200

    with_station(scenario, port, wait=False)


# ---------------------------------------------------------------------- process


@pytest.mark.usefixtures("renderer")
def test_process_of_the_cameras(tmp_path):
    """From the first camera of a project to the last one, with the real process."""
    port, camera_port = free_port(), free_port()
    workspace = Workspace(tmp_path)
    workspace.create("Zelle")
    cameras = CameraProcess(f"http://localhost:{port}", "127.0.0.1")
    app = create_app(workspace, "Zelle", cameras=cameras)
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()

    def call(path, body=None, method=None, port=port):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(f"http://localhost:{port}{path}", data, method=method)
        request.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(request, timeout=10) as r:
            return r.read()

    def until(action, seconds=15.0):
        end = time.monotonic() + seconds
        while True:
            try:
                return action()
            except urllib.error.URLError:
                assert time.monotonic() < end, cameras.note or cameras.states
                time.sleep(0.05)

    def brightness():
        image = Image.open(io.BytesIO(call("/image.png", port=camera_port)))
        return np.asarray(image, float).mean()

    try:
        until(lambda: call("/api/projects"))
        assert cameras._process is None
        body = {"kind": "box", "params": {"x": 200, "y": 200}}
        part = int(call("/api/objects/template", body))
        call(f"/api/objects/{part}", {"geometry": {"color": "#000000"}}, "PATCH")
        body = {"kind": "camera", "params": {"width": 320, "height": 240, "focal": 1.6}}
        camera = int(call("/api/objects/template", body))
        call(f"/api/objects/{camera}", {"camera": {"port": camera_port}}, "PATCH")
        dark = until(brightness)
        for k in range(1, 6):  # every picture shows what was changed before
            call(f"/api/objects/{part}", {"pose": {"x": 1000 * (k % 2)}}, "PATCH")
            assert (brightness() > dark + 20) == (k % 2 == 1)
        info = json.loads(call("/info.json", port=camera_port))
        assert (info["width"], info["pose"]["z"], info["pose"]["relative_to"]) == (320, 500, "Welt")
        assert np.allclose(info["camera_matrix"], [[463.768, 0, 159.5], [0, 463.768, 119.5], [0, 0, 1]])
        end = time.monotonic() + 5
        while str(camera) not in cameras.states:
            assert time.monotonic() < end
            time.sleep(0.05)
        assert cameras.states == {str(camera): {"fps": 0, "error": ""}}
        process = cameras._process
        call(f"/api/objects/{camera}", method="DELETE")
        assert process.poll() is not None and cameras.states == {}
        call("/api/undo", method="POST")
        until(brightness)
        process = cameras._process
    finally:
        server.should_exit = True
        thread.join(15)
    assert process.poll() is not None
