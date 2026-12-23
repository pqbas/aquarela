import io
import sqlite3
import struct
import time
import zlib
from pathlib import Path

import pytest
from PIL import Image, PngImagePlugin

MAX_FILES = 5
MAX_BYTES = 100_000
PIXEL_LIMIT = 178_956_970


@pytest.fixture(autouse=True)
def small_limits(monkeypatch):
    monkeypatch.setenv("TELESCOPE_MAX_UPLOAD_FILES", str(MAX_FILES))
    monkeypatch.setenv("TELESCOPE_MAX_UPLOAD_BYTES", str(MAX_BYTES))


def encode(fmt, size=(12, 8), **options):
    buffer = io.BytesIO()
    Image.new("RGB", size, "red").save(buffer, fmt, **options)
    return buffer.getvalue()


def png(size=(12, 8)):
    return encode("PNG", size)


def with_orientation(fmt, value):
    exif = Image.Exif()
    exif[0x0112] = value
    return encode(fmt, exif=exif.tobytes())


def png_of_exact_size(total):
    filler = 0
    while True:
        info = PngImagePlugin.PngInfo()
        info.add_text("k", "x" * filler)
        data = encode("PNG", (4, 4), pnginfo=info)
        if len(data) >= total:
            assert len(data) == total
            return data
        filler += total - len(data)


def huge_header_png(width, height):
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    row = b"\x00" + bytes((width + 7) // 8)
    compressor = zlib.compressobj(9)
    data = b"".join(compressor.compress(row) for _ in range(height))
    data += compressor.flush()
    ihdr = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", data)
        + chunk(b"IEND", b"")
    )


def animated_webp():
    frames = [Image.new("RGB", (12, 8), c) for c in ("red", "blue", "green")]
    buffer = io.BytesIO()
    frames[0].save(buffer, "WEBP", save_all=True, append_images=frames[1:], duration=50)
    return buffer.getvalue()


def upload(client, pid, files):
    parts = [
        ("files", (name, data, "application/octet-stream")) for name, data in files
    ]
    return client.post(f"/api/projects/{pid}/images", files=parts)


def add(client, project, files):
    r = upload(client, project["id"], files)
    assert r.status_code == 200
    return r.json()


def names(project):
    return sorted(p.name for p in Path(project["path"]).iterdir())


def listed(client, project):
    return client.get(f"/api/projects/{project['id']}/images").json()["items"]


def codes(body):
    return [f["error"]["code"] for f in body["failed"]]


@pytest.fixture
def legacy_project(client, db_path, tmp_path):
    folder = tmp_path / "mine"
    folder.mkdir()
    now = int(time.time() * 1000)
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO projects (id, name, type, root_path, owns_folder, created_at, updated_at) "
        "VALUES ('old1', 'Old', 'detection', ?, 0, ?, ?)",
        (str(folder.resolve()), now, now),
    )
    con.commit()
    con.close()
    return {"id": "old1", "path": str(folder.resolve())}


@pytest.mark.parametrize(
    "name, data, size",
    [
        ("a.jpg", encode("JPEG"), (12, 8)),
        ("b.JPEG", encode("JPEG", (9, 15)), (9, 15)),
        ("c.png", png((7, 5)), (7, 5)),
        ("d.webp", encode("WEBP"), (12, 8)),
        ("e.bmp", encode("BMP", (6, 10)), (6, 10)),
        ("f.PNG", png(), (12, 8)),
        ("g.webp", animated_webp(), (12, 8)),
    ],
)
def test_each_format_is_stored_byte_for_byte(client, project, name, data, size):
    body = add(client, project, [(name, data)])
    assert body["failed"] == []
    [image] = body["added"]
    assert image["name"] == name and image["status"] == "todo"
    assert (image["width"], image["height"]) == size
    assert (Path(project["path"]) / name).read_bytes() == data
    assert client.get(f"/api/images/{image['id']}/file").content == data
    assert listed(client, project) == [image]
    detail = client.get(f"/api/projects/{project['id']}").json()
    assert detail["image_counts"]["todo"] == 1


@pytest.mark.parametrize(
    "fmt, orientation, size",
    [(f, o, (8, 12) if o >= 5 else (12, 8)) for f in ["JPEG"] for o in range(1, 9)]
    + [("PNG", 6, (12, 8)), ("WEBP", 6, (12, 8))],
)
def test_size_follows_exif_orientation_only_for_jpeg(
    client, project, fmt, orientation, size
):
    name = "a." + fmt.lower().replace("jpeg", "jpg")
    [image] = add(client, project, [(name, with_orientation(fmt, orientation))])[
        "added"
    ]
    assert (image["width"], image["height"]) == size


def test_unreadable_exif_never_rejects_the_file(client, project):
    data = encode("JPEG", exif=b"Exif\x00\x00not an exif block")
    body = add(client, project, [("a.jpg", data)])
    assert body["failed"] == []
    assert (body["added"][0]["width"], body["added"][0]["height"]) == (12, 8)


def test_a_batch_keeps_the_order_sent_and_reports_each_file_on_its_own(client, project):
    files = [
        ("c.png", png()),
        ("../notes.txt", b"hello"),
        ("a.jpg", encode("JPEG")),
        ("b.png", png()[:-20]),
        ("", b"x"),
        ("d.bmp", encode("BMP")),
    ]
    body = add(client, project, files)
    added = [i["name"] for i in body["added"]]
    assert added == ["c.png", "a.jpg", "d.bmp"]
    ids = [i["id"] for i in body["added"]]
    assert ids == sorted(ids) and len(set(ids)) == 3
    assert [f["file"] for f in body["failed"]] == ["../notes.txt", "b.png", ""]
    assert codes(body) == ["unsupported_file"] * 3
    assert all(f["error"]["message"] for f in body["failed"])
    assert [i["name"] for i in listed(client, project)] == added
    assert names(project) == sorted(added)
    detail = client.get(f"/api/projects/{project['id']}").json()
    assert detail["image_counts"]["todo"] == 3


def test_all_files_rejected_still_answers_200(client, project):
    body = add(client, project, [("a.txt", b"x")])
    assert body["added"] == [] and codes(body) == ["unsupported_file"]


def test_unknown_project_is_404_before_the_body_is_checked(client):
    r = client.post("/api/projects/nope/images", json={})
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "request_kwargs",
    [
        {"json": {"files": []}},
        {"data": {"note": "hi"}},
        {"files": [("other", ("a.png", b"x", "image/png"))]},
        {
            "files": [
                ("files", ("a.png", b"x", "image/png")),
                ("extra", ("b.png", b"x", "image/png")),
            ]
        },
    ],
    ids=["json", "no_files_part", "wrong_part_name", "extra_part"],
)
def test_malformed_body_is_422_and_adds_nothing(client, project, request_kwargs):
    r = client.post(f"/api/projects/{project['id']}/images", **request_kwargs)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"
    assert names(project) == []


def test_the_file_count_limit_is_inclusive(client, project):
    at_limit = [(f"{i}.png", png()) for i in range(MAX_FILES)]
    assert len(add(client, project, at_limit)["added"]) == MAX_FILES
    over = [(f"x{i}.png", png()) for i in range(MAX_FILES + 1)]
    r = upload(client, project["id"], over)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"
    assert len(names(project)) == MAX_FILES


@pytest.mark.parametrize("damage", ["missing", "is_a_file"])
def test_a_broken_project_folder_is_500_storage_error(client, project, damage):
    folder = Path(project["path"])
    folder.rmdir()
    if damage == "is_a_file":
        folder.write_text("not a folder")
    r = upload(client, project["id"], [("a.png", png())])
    assert r.status_code == 500 and r.json()["error"]["code"] == "storage_error"
    r = client.post(f"/api/projects/{project['id']}/images", data={"note": "hi"})
    assert r.status_code == 422


def test_the_size_limit_is_inclusive_and_checked_first(client, project):
    body = add(
        client,
        project,
        [
            ("exact.png", png_of_exact_size(MAX_BYTES)),
            ("over.png", png_of_exact_size(MAX_BYTES + 1)),
            ("over.txt", b"x" * (MAX_BYTES + 1)),
        ],
    )
    assert [i["name"] for i in body["added"]] == ["exact.png"]
    assert [f["file"] for f in body["failed"]] == ["over.png", "over.txt"]
    assert codes(body) == ["file_too_large"] * 2
    assert names(project) == ["exact.png"]


@pytest.mark.parametrize(
    "name, data",
    [
        ("empty.png", b""),
        ("text.png", b"not an image"),
        ("truncated.png", png((64, 64))[:-30]),
        ("damaged.png", png((64, 64))[:40] + b"\xff" * 40 + png((64, 64))[80:]),
        ("png_named_jpg.jpg", png()),
        ("jpeg_named_png.png", encode("JPEG")),
        ("anim.gif", encode("GIF")),
        ("noextension", png()),
        (".", png()),
        ("", png()),
        (".png", png()),
    ],
)
def test_unsupported_files(client, project, name, data):
    body = add(client, project, [(name, data)])
    assert body["added"] == [] and codes(body) == ["unsupported_file"]
    assert names(project) == []


def test_the_format_is_read_from_the_bytes_not_the_content_type(client, project):
    r = client.post(
        f"/api/projects/{project['id']}/images",
        files=[("files", ("a.png", b"plain text", "image/png"))],
    )
    assert codes(r.json()) == ["unsupported_file"]


def test_a_header_over_the_pixel_limit_is_rejected(client, project):
    data = huge_header_png(20_000, 8_950)
    assert 20_000 * 8_950 > PIXEL_LIMIT and len(data) <= MAX_BYTES
    body = add(client, project, [("drone.png", data)])
    assert body["added"] == [] and codes(body) == ["unsupported_file"]


@pytest.mark.parametrize(
    "sent, stored",
    [
        ("dir/sub/a.png", "a.png"),
        ("C:\\Users\\ana\\a.png", "a.png"),
        ("../../a.png", "a.png"),
        ('a:b*c?d"e<f>g|h.png', "a-b-c-d-e-f-g-h.png"),
        ("a\x07b.png", "a-b.png"),
        ("  a.png  ", "a.png"),
        ("..a.png..", "a.png"),
        ("scan.tar.jpg", "scan.tar.jpg"),
        ("photo.png.", "photo.png"),
        ("e\u0301.png", "\u00e9.png"),
        ("x" * 150 + ".png", "x" * 100 + ".png"),
        ("x" * 99 + ". y.png", "x" * 99 + ".png"),
        ("CON.png", "image.png"),
        ("lpt9.png", "image.png"),
        ("Nul.v2.png", "image.png"),
        ("Console.png", "Console.png"),
    ],
)
def test_names_are_cleaned(client, project, sent, stored):
    data = encode("JPEG") if stored.endswith(".jpg") else png()
    body = add(client, project, [(sent, data)])
    assert body["failed"] == []
    assert body["added"][0]["name"] == stored
    assert names(project) == [stored]


@pytest.mark.parametrize(
    "first, second",
    [
        ("Dog.png", "dog.PNG"),
        ("\u00e9.png", "e\u0301.png"),
        ("a:b.png", "a-b.png"),
        ("CON.png", "image.png"),
    ],
)
def test_a_name_used_by_an_image_is_taken(client, project, first, second):
    stored = add(client, project, [(first, png((5, 5)))])["added"][0]["name"]
    body = add(client, project, [(second, png((9, 9)))])
    assert body["added"] == [] and codes(body) == ["name_taken"]
    assert body["failed"][0]["file"] == second
    assert [i["name"] for i in listed(client, project)] == [stored]
    assert (Path(project["path"]) / stored).read_bytes() == png((5, 5))


def test_a_name_used_earlier_in_the_same_request_is_taken(client, project):
    body = add(client, project, [("a.png", png((5, 5))), ("A.PNG", png((9, 9)))])
    assert [i["name"] for i in body["added"]] == ["a.png"]
    assert codes(body) == ["name_taken"]
    assert (Path(project["path"]) / "a.png").read_bytes() == png((5, 5))


@pytest.mark.parametrize("kind", ["file", "folder"])
def test_anything_in_the_folder_takes_the_name_even_without_a_row(
    client, project, kind
):
    taken = Path(project["path"]) / "Mine.png"
    taken.write_bytes(b"keep") if kind == "file" else taken.mkdir()
    body = add(client, project, [("mine.PNG", png()), ("free.png", png())])
    assert codes(body) == ["name_taken"]
    assert [i["name"] for i in body["added"]] == ["free.png"]
    assert [i["name"] for i in listed(client, project)] == ["free.png"]
    if kind == "file":
        assert taken.read_bytes() == b"keep"


def test_a_folder_the_user_already_had_gets_the_same_protection(client, legacy_project):
    folder = Path(legacy_project["path"])
    (folder / "old.jpg").write_bytes(b"keep")
    body = add(
        client, legacy_project, [("OLD.jpg", encode("JPEG")), ("new.png", png())]
    )
    assert codes(body) == ["name_taken"]
    assert [i["name"] for i in body["added"]] == ["new.png"]
    assert (folder / "old.jpg").read_bytes() == b"keep"


def test_unsupported_and_too_large_come_before_name_taken(client, project):
    add(client, project, [("a.png", png())])
    body = add(
        client,
        project,
        [("a.png", b"not an image"), ("A.png", png_of_exact_size(MAX_BYTES + 1))],
    )
    assert codes(body) == ["unsupported_file", "file_too_large"]
