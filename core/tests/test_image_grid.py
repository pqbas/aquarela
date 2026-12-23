import io
from pathlib import Path

import pytest
from PIL import Image

MISSING = "01JZZZZZZZZZZZZZZZZZZZZZZZ"
TOLERANCE = 10


@pytest.fixture(autouse=True)
def cache_dir(tmp_path, monkeypatch):
    path = tmp_path / "cache"
    monkeypatch.setenv("GAZERBEAM_CACHE_DIR", str(path))
    return path


def encode(image, fmt, **options):
    buffer = io.BytesIO()
    image.save(buffer, fmt, **options)
    return buffer.getvalue()


def upload(client, project, files):
    parts = [("files", (n, d, "application/octet-stream")) for n, d in files]
    r = client.post(f"/api/projects/{project['id']}/images", files=parts)
    assert r.status_code == 200
    body = r.json()
    assert body["failed"] == []
    return body["added"]


def add_one(client, project, name, data):
    [image] = upload(client, project, [(name, data)])
    return image


def thumbnail(client, iid):
    r = client.get(f"/api/images/{iid}/thumbnail")
    assert r.status_code == 200
    return Image.open(io.BytesIO(r.content)), r


def close(pixel, expected):
    return all(abs(a - b) <= TOLERANCE for a, b in zip(pixel, expected))


def plain(size, color):
    return Image.new("RGB", size, color)


def split_red_blue(size):
    image = Image.new("RGB", size, "blue")
    image.paste(Image.new("RGB", (size[0] // 2, size[1]), "red"), (0, 0))
    return image


@pytest.mark.parametrize(
    "size, expected",
    [
        ((1000, 500), (384, 192)),
        ((500, 1000), (192, 384)),
        ((768, 3), (384, 2)),
        ((10000, 3), (384, 1)),
        ((3, 10000), (1, 384)),
        ((385, 385), (384, 384)),
        ((384, 200), (384, 200)),
        ((10, 5), (10, 5)),
    ],
)
def test_thumbnail_size_is_exact(client, project, size, expected):
    image = add_one(client, project, "a.png", encode(plain(size, "red"), "PNG"))
    thumb, r = thumbnail(client, image["id"])
    assert r.headers["content-type"] == "image/jpeg"
    assert thumb.format == "JPEG"
    assert thumb.size == expected


@pytest.mark.parametrize(
    "orientation, top, bottom",
    [(6, "red", "blue"), (8, "blue", "red")],
)
def test_thumbnail_follows_exif_orientation(client, project, orientation, top, bottom):
    exif = Image.Exif()
    exif[0x0112] = orientation
    data = encode(split_red_blue((400, 200)), "JPEG", exif=exif.tobytes(), quality=95)
    image = add_one(client, project, "a.jpg", data)
    assert (image["width"], image["height"]) == (200, 400)
    thumb, _ = thumbnail(client, image["id"])
    assert thumb.size == (192, 384)
    rgb = thumb.convert("RGB")
    expect = {"red": (255, 0, 0), "blue": (0, 0, 255)}
    assert close(rgb.getpixel((96, 96)), expect[top])
    assert close(rgb.getpixel((96, 288)), expect[bottom])


def gray():
    return Image.new("L", (40, 30), 128), "PNG", (128, 128, 128)


def palette():
    image = Image.new("P", (40, 30), 0)
    image.putpalette([0, 200, 0] + [0] * 765)
    return image, "PNG", (0, 200, 0)


def sixteen_bit():
    return Image.new("I;16", (40, 30), 32768), "PNG", (128, 128, 128)


def cmyk():
    return Image.new("CMYK", (40, 30), (0, 0, 0, 255)), "JPEG", (0, 0, 0)


def rgba_half():
    return Image.new("RGBA", (40, 30), (255, 0, 0, 128)), "PNG", (255, 127, 127)


def rgba_clear():
    return Image.new("RGBA", (40, 30), (0, 0, 255, 0)), "PNG", (255, 255, 255)


def rgba_opaque():
    return Image.new("RGBA", (40, 30), (0, 0, 255, 255)), "PNG", (0, 0, 255)


def la_half():
    return Image.new("LA", (40, 30), (0, 128)), "PNG", (127, 127, 127)


def webp_alpha():
    return Image.new("RGBA", (40, 30), (0, 255, 0, 64)), "WEBP", (191, 255, 191)


@pytest.mark.parametrize(
    "make",
    [
        gray,
        palette,
        sixteen_bit,
        cmyk,
        rgba_half,
        rgba_clear,
        rgba_opaque,
        la_half,
        webp_alpha,
    ],
)
def test_thumbnail_is_rgb_with_transparency_over_white(client, project, make):
    source, fmt, expected = make()
    kwargs = {"lossless": True} if fmt == "WEBP" else {}
    image = add_one(client, project, f"a.{fmt.lower()}", encode(source, fmt, **kwargs))
    thumb, _ = thumbnail(client, image["id"])
    assert thumb.mode == "RGB"
    assert close(thumb.getpixel((20, 15)), expected)


def test_animated_webp_thumbnail_shows_first_frame(client, project):
    frames = [Image.new("RGB", (40, 30), c) for c in ("red", "blue", "green")]
    data = encode(
        frames[0], "WEBP", save_all=True, append_images=frames[1:], duration=50
    )
    image = add_one(client, project, "a.webp", data)
    thumb, _ = thumbnail(client, image["id"])
    assert close(thumb.convert("RGB").getpixel((20, 15)), (255, 0, 0))


def test_thumbnail_cache_control_header(client, project):
    image = add_one(client, project, "a.png", encode(plain((20, 10), "red"), "PNG"))
    _, r = thumbnail(client, image["id"])
    assert r.headers["cache-control"] == "private, max-age=31536000, immutable"


def test_thumbnail_of_missing_image_is_not_found(client, project):
    r = client.get(f"/api/images/{MISSING}/thumbnail")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_thumbnail_is_not_found_once_the_file_is_gone(client, project):
    image = add_one(client, project, "a.png", encode(plain((20, 10), "red"), "PNG"))
    thumbnail(client, image["id"])
    (Path(project["path"]) / "a.png").unlink()
    r = client.get(f"/api/images/{image['id']}/thumbnail")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_thumbnail_of_unreadable_file_is_not_found(client, project):
    image = add_one(client, project, "a.png", encode(plain((20, 10), "red"), "PNG"))
    (Path(project["path"]) / "a.png").write_bytes(b"not an image")
    r = client.get(f"/api/images/{image['id']}/thumbnail")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def make_class(client, pid, name, key):
    r = client.post(
        f"/api/projects/{pid}/classes",
        json={"name": name, "color": "#ff0000", "key": key},
    )
    assert r.status_code == 201
    return r.json()["id"]


def save_shapes(client, iid, shapes):
    r = client.put(
        f"/api/images/{iid}/annotations", json={"version": 0, "shapes": shapes}
    )
    assert r.status_code == 200


@pytest.fixture
def grid(client, project):
    pid = project["id"]
    cat = make_class(client, pid, "cat", "1")
    data = encode(plain((100, 50), "red"), "PNG")
    images = upload(client, project, [(f"{n}.png", data) for n in "abcd"])
    first, second = images[0]["id"], images[1]["id"]
    save_shapes(
        client,
        first,
        [
            {
                "id": "s9",
                "class_id": cat,
                "type": "box",
                "x": 5,
                "y": 6,
                "w": 4,
                "h": 4,
            },
            {
                "id": "s1",
                "class_id": cat,
                "type": "box",
                "x": 1,
                "y": 2,
                "w": 30,
                "h": 20,
            },
        ],
    )
    save_shapes(
        client,
        second,
        [{"id": "t1", "class_id": cat, "type": "box", "x": 9, "y": 9, "w": 4, "h": 4}],
    )
    r = client.patch(f"/api/images/{images[2]['id']}", json={"status": "done"})
    assert r.status_code == 200
    return pid, images


def items(client, pid, query=""):
    r = client.get(f"/api/projects/{pid}/images{query}")
    assert r.status_code == 200
    return r.json()


def test_include_shapes_returns_saved_shapes_per_item(client, grid):
    pid, images = grid
    body = items(client, pid, "?include=shapes")
    assert [i["id"] for i in body["items"]] == [i["id"] for i in images]
    for item in body["items"]:
        saved = client.get(f"/api/images/{item['id']}/annotations").json()
        assert item["shapes"] == saved["shapes"]
        assert "version" not in item
    assert [s["id"] for s in body["items"][0]["shapes"]] == ["s9", "s1"]
    assert body["items"][3]["shapes"] == []


@pytest.mark.parametrize(
    "include",
    [
        "",
        "Shapes",
        "SHAPES",
        "shapes,status",
        "status",
        ["shapes", "shapes"],
        "classes",
    ],
)
def test_invalid_include_is_rejected(client, grid, include):
    pid, _ = grid
    values = include if isinstance(include, list) else [include]
    r = client.get(
        f"/api/projects/{pid}/images", params=[("include", v) for v in values]
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


@pytest.mark.parametrize(
    "params",
    [{"include": "nope"}, {"status": "nope"}, {"limit": 0}, {"cursor": "nope"}],
)
def test_missing_project_is_not_found_before_invalid_parameters(client, params):
    r = client.get(f"/api/projects/{MISSING}/images", params=params)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def strip(items):
    return [{k: v for k, v in i.items() if k != "shapes"} for i in items]


@pytest.mark.parametrize("query", ["", "?status=todo", "?status=done", "?limit=2"])
def test_include_does_not_change_items_filter_or_paging(client, grid, query):
    pid, _ = grid
    joiner = "&" if query else "?"
    plain_body = items(client, pid, query)
    with_body = items(client, pid, f"{query}{joiner}include=shapes")
    assert strip(with_body["items"]) == plain_body["items"]
    assert with_body["next"] == plain_body["next"]


def test_cursor_works_across_requests_with_and_without_include(client, grid):
    pid, images = grid
    with_first = items(client, pid, "?limit=2&include=shapes")
    plain_first = items(client, pid, "?limit=2")
    cursor = with_first["next"]
    assert cursor == plain_first["next"] and cursor
    rest_plain = items(client, pid, f"?limit=2&cursor={cursor}")
    rest_with = items(client, pid, f"?limit=2&cursor={cursor}&include=shapes")
    assert [i["id"] for i in rest_plain["items"]] == [i["id"] for i in images[2:]]
    assert strip(rest_with["items"]) == rest_plain["items"]
    assert rest_with["items"][0]["shapes"] == []
