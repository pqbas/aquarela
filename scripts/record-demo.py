"""Record the demo video shown in the README and on the portfolio.

It starts Telescope on a free port with its database and project folder in a
temporary directory, so your real data in ~/.telescope and ~/telescope is never
touched. It seeds a "Blueberries" detection project from a COCO dataset, drives
the app headlessly with Playwright (grid, open an image, draw three boxes, pick
classes, mark it done, back to the grid), captures the page with the Chrome
DevTools screencast and encodes it with ffmpeg.

    (cd web && pnpm install && pnpm build)
    uv run --with playwright python scripts/record-demo.py --coco ~/aquarela/vision/dataset_coco/train --out /tmp/demo

Writes demo.mp4 (1400x832, H.264, no audio), demo.jpg (poster) and demo.gif
(960 px, for the README) in --out. Needs ffmpeg and a Playwright Chromium
(`uv run --with playwright playwright install chromium`).
"""

import argparse
import base64
import contextlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
W, H = 1400, 832
IMAGE_TO_LABEL = "h4_003_r0c1.jpg"
BOXES_ON_REAL_BERRIES_IN_IMAGE_PIXELS = [
    (257, 322, 40, 40, "ripe"),
    (192, 164, 37, 37, "ripe"),
    (368, 122, 29, 29, "turning"),
]
CLASSES = [(0, "green", "#3fb68b"), (1, "turning", "#d35fb7"), (2, "ripe", "#4f9dde")]
CURSOR = """
window.addEventListener('DOMContentLoaded', () => {
  const c = document.createElement('div');
  c.innerHTML = '<svg width="22" height="26" viewBox="0 0 22 26"><path d="M2 2 L2 21 L7 16.5 L10.5 24 L14 22.5 L10.5 15 L17 15 Z" fill="#fff" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></svg>';
  Object.assign(c.style, {position: 'fixed', left: '0', top: '0', zIndex: 2147483647, pointerEvents: 'none',
    transform: 'translate(700px,500px)', filter: 'drop-shadow(0 1px 2px rgba(0,0,0,.5))'});
  document.body.appendChild(c);
  window.addEventListener('mousemove', e => { c.style.transform = `translate(${e.clientX - 2}px,${e.clientY - 2}px)`; }, true);
});
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Api:
    def __init__(self, base: str):
        self.base, self.origin = base + "/api", base

    def req(self, method, path, body=None):
        r = urllib.request.Request(
            self.base + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", "Origin": self.origin},
        )
        return json.load(urllib.request.urlopen(r))

    def upload(self, path, files):
        args = []
        for f in files:
            args += ["-F", f"files=@{f}"]
        out = subprocess.run(
            ["curl", "-sf", "-H", f"Origin: {self.origin}", *args, self.base + path],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return json.loads(out)


def seed(api: Api, coco_dir: Path) -> str:
    """A Blueberries project with 18 images: 9 done, 3 in review, 6 to do."""
    coco = json.loads((coco_dir / "_annotations.coco.json").read_text())
    pid = api.req("POST", "/projects", {"name": "Blueberries", "type": "detection"})["id"]
    cls = {cid: api.req("POST", f"/projects/{pid}/classes", {"name": n, "color": c})["id"] for cid, n, c in CLASSES}
    imgs = sorted(coco["images"], key=lambda i: i["file_name"])[:18]
    added = {
        a["name"]: a for a in api.upload(f"/projects/{pid}/images", [coco_dir / i["file_name"] for i in imgs])["added"]
    }
    for k, im in enumerate(imgs[:12]):
        a = added[im["file_name"]]
        shapes = []
        for an in coco["annotations"]:
            if an["image_id"] != im["id"]:
                continue
            x, y, w, h = an["bbox"]
            x, y = max(0, x), max(0, y)
            w, h = min(w, a["width"] - x), min(h, a["height"] - y)
            if w > 0 and h > 0:
                shapes.append(
                    {
                        "id": uuid.uuid4().hex,
                        "class_id": cls[an["category_id"]],
                        "type": "box",
                        "x": x,
                        "y": y,
                        "w": w,
                        "h": h,
                    }
                )
        api.req("PUT", f"/images/{a['id']}/annotations", {"version": 0, "shapes": shapes})
        api.req("PATCH", f"/images/{a['id']}", {"status": "done" if k < 9 else "in_review"})
    return pid


def record(base: str, pid: str, frames_dir: Path) -> list:
    frames = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": W, "height": H}, device_scale_factor=1)
        ctx.add_init_script(CURSOR)
        pg = ctx.new_page()
        pg.goto(f"{base}/projects/{pid}")
        pg.locator("a.tile").first.wait_for()
        pg.wait_for_timeout(1500)
        pos = [700, 500]
        pg.mouse.move(*pos)
        cdp = ctx.new_cdp_session(pg)

        def on_frame(ev):
            fn = frames_dir / f"{len(frames):05d}.jpg"
            fn.write_bytes(base64.b64decode(ev["data"]))
            frames.append((ev["metadata"]["timestamp"], str(fn)))
            with contextlib.suppress(PlaywrightError):
                cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})

        cdp.on("Page.screencastFrame", on_frame)

        def wait(ms):
            pg.wait_for_timeout(ms)

        def glide(x, y, ms=600):
            x0, y0 = pos
            n = max(2, int(ms / 16))
            for i in range(1, n + 1):
                t = i / n
                e = t * t * (3 - 2 * t)
                pg.mouse.move(x0 + (x - x0) * e, y0 + (y - y0) * e)
                wait(16)
            pos[:] = [x, y]

        def to_screen(x, y):
            r = pg.evaluate("""(() => { const st = Konva.stages[0]; const im = st.findOne('Image');
              const r = im.getClientRect(); const c = st.container().getBoundingClientRect();
              return [c.x + r.x, c.y + r.y, r.width / im.image().naturalWidth]; })()""")
            return r[0] + x * r[2], r[1] + y * r[2], r[2]

        cdp.send(
            "Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": W, "maxHeight": H, "everyNthFrame": 1}
        )
        wait(150)
        pg.mouse.move(701, 500)
        pos[:] = [701, 500]
        wait(1100)
        tile = pg.locator(f'a.tile[title="{IMAGE_TO_LABEL}"]').bounding_box()
        glide(tile["x"] + tile["width"] / 2, tile["y"] + tile["height"] / 2, 700)
        wait(250)
        pg.mouse.click(*pos)
        wait(700)
        pg.keyboard.press("b")
        glide(560, 330, 450)
        wait(100)
        pg.keyboard.down("Control")
        for _ in range(12):
            pg.mouse.wheel(0, -4)
            wait(28)
        pg.keyboard.up("Control")
        wait(350)
        for bx, by, bw, bh, name in BOXES_ON_REAL_BERRIES_IN_IMAGE_PIXELS:
            x, y, k = to_screen(bx, by)
            glide(x, y, 420)
            wait(80)
            pg.mouse.down()
            glide(x + bw * k, y + bh * k, 320)
            pg.mouse.up()
            wait(260)
            opt = (
                pg.locator("[role=option]")
                .filter(has=pg.locator(".nm", has_text=name))
                .first.bounding_box(timeout=5000)
            )
            glide(opt["x"] + 28, opt["y"] + opt["height"] / 2, 300)
            wait(110)
            pg.mouse.click(*pos)
            wait(260)
        wait(200)
        pg.locator("select[aria-label=Status]").select_option(label="Done")
        back = pg.locator("nav.crumb a.here").bounding_box()
        glide(back["x"] + back["width"] / 2, back["y"] + back["height"] / 2, 650)
        wait(150)
        pg.mouse.click(*pos)
        wait(500)
        glide(1000, 720, 700)
        wait(1700)
        cdp.send("Page.stopScreencast")
        wait(200)
        b.close()
    return frames


def encode(frames: list, out: Path, length: float, poster_at: float) -> None:
    """Hold each screencast frame until the next one, cut at `length` seconds."""
    base = frames[0][0]
    lines = []
    for i, (t, f) in enumerate(frames):
        nt = frames[i + 1][0] if i + 1 < len(frames) else t + 0.5
        a, b = t - base, min(nt - base, length)
        if b > a:
            lines.append(f"file '{f}'\nduration {b - a:.4f}")
    lines.append(lines[-1].split("\n")[0])
    lst = out / "frames.txt"
    lst.write_text("\n".join(lines) + "\n")
    ff = ["ffmpeg", "-v", "error", "-y"]
    mp4 = out / "demo.mp4"
    subprocess.run(
        [
            *ff,
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(lst),
            "-vf",
            "fps=30,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "veryslow",
            "-crf",
            "28",
            "-profile:v",
            "high",
            "-movflags",
            "+faststart",
            "-an",
            str(mp4),
        ],
        check=True,
    )
    subprocess.run(
        [*ff, "-ss", str(poster_at), "-i", str(mp4), "-frames:v", "1", "-q:v", "4", str(out / "demo.jpg")], check=True
    )
    subprocess.run(
        [
            *ff,
            "-i",
            str(mp4),
            "-vf",
            "fps=12,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer:bayer_scale=4",
            "-loop",
            "0",
            str(out / "demo.gif"),
        ],
        check=True,
    )


def wait_until_up(base: str, log: str) -> None:
    for _ in range(120):
        try:
            urllib.request.urlopen(base + "/api/projects")
            return
        except OSError:
            time.sleep(0.25)
    sys.exit(f"the server did not start, see {log}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument(
        "--coco", type=Path, required=True, help="COCO folder with the blueberry images and _annotations.coco.json"
    )
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--length", type=float, default=15.0, help="seconds kept from the start")
    ap.add_argument("--poster-at", type=float, default=11.6, help="second used as the poster")
    args = ap.parse_args()
    frames_dir = args.out / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for f in frames_dir.glob("*.jpg"):
        f.unlink()

    with tempfile.TemporaryDirectory(prefix="telescope-demo-") as tmp:
        env = {
            **os.environ,
            "TELESCOPE_DATABASE_URL": f"sqlite:///{tmp}/telescope.db",
            "TELESCOPE_PROJECTS_DIR": f"{tmp}/projects",
            "TELESCOPE_CACHE_DIR": f"{tmp}/cache",
            "TELESCOPE_TRASH_DIR": f"{tmp}/trash",
        }
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        log = f"{tmp}/server.log"
        with open(log, "w") as log_file:
            server = subprocess.Popen(
                ["uv", "run", "--project", str(ROOT / "core"), "telescope", "--port", str(port), "--no-browser"],
                env=env,
                stdout=log_file,
                stderr=subprocess.STDOUT,
            )
            try:
                wait_until_up(base, log)
                frames = record(base, seed(Api(base), args.coco.expanduser()), frames_dir)
            finally:
                server.terminate()
                server.wait(10)
    encode(frames, args.out, args.length, args.poster_at)
    print(f"{len(frames)} frames, wrote {args.out}/demo.mp4, demo.jpg and demo.gif")


if __name__ == "__main__":
    main()
