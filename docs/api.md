# API

Version 0.1. JSON under `/api`. Coordinates are image pixels, IDs are ULIDs,
times are Unix milliseconds.

Unless stated otherwise, `GET`, `PATCH` and `PUT` answer `200` with the
resource, `POST` answers `201` with the new resource, and `DELETE` answers
`204` with no body.

## Global

### Host and origin

- **Host.** The core listens on `127.0.0.1` and accepts only `Host` values
  `localhost`, `127.0.0.1` or `[::1]`, any port, any letter case. Any other
  host, or none, gets `400 invalid_host` on every path, the web app included.
- **Origin.** Applies to every `POST`, `PUT`, `PATCH` and `DELETE`, after the
  host check. No `Origin` header passes. Otherwise it must be exactly
  `http://` plus the request's `Host`, ignoring case; anything else
  (`https://…`, another port, `null`) gets `403 invalid_origin`.
- The core sends no CORS headers. The Vite dev proxy must keep `changeOrigin`
  off so `Host` and `Origin` match.

### Errors

```json
{"error": {"code": "version_conflict", "message": "…"}}
```

Clients act on `code`; `message` is for people and may change. `details` is
present only for `class_in_use`.

| Code               | Status | When                                                           |
| ------------------ | ------ | -------------------------------------------------------------- |
| `invalid_host`     | 400    | `Host` is not a name of this machine                           |
| `invalid_origin`   | 403    | A write comes from another origin                              |
| `not_found`        | 404    | Project, class, image or file does not exist                   |
| `name_taken`       | 409    | Another project, or class in the project, has that name        |
| `key_taken`        | 409    | Another class in the project uses that key                     |
| `class_in_use`     | 409    | Deleting a class that some shape uses                          |
| `version_conflict` | 409    | Annotations changed since the client read them                 |
| `invalid_request`  | 422    | Body or parameter missing or not valid                         |
| `storage_error`    | 500    | Project folder cannot be created, used or sent to the trash    |
| `name_taken`, `unsupported_file`, `file_too_large`, `storage_error` | — | Per-file errors inside `failed` when adding images |

### Pagination

Cursor based. `limit` is 1 to 1000, default 100. The response is
`{items, next}`; `next` is `null` on the last page, otherwise pass it back
unchanged as `cursor`.

## Health

| Method | Path          | Response               |
| ------ | ------------- | ---------------------- |
| GET    | `/api/health` | Plain text `ok`        |

## Projects

| Method | Path                  | Request       | Response       | Errors                       |
| ------ | --------------------- | ------------- | -------------- | ---------------------------- |
| GET    | `/api/projects`       | —             | `ProjectSummary[]` | —                        |
| POST   | `/api/projects`       | `ProjectIn`   | `Project`      | 409 `name_taken`, 422, 500   |
| GET    | `/api/projects/{pid}` | —             | `ProjectSummary` | 404                        |
| PATCH  | `/api/projects/{pid}` | `ProjectIn`   | `Project`      | 404, 409 `name_taken`, 422   |
| DELETE | `/api/projects/{pid}` | —             | 204            | 404, 500                     |

**ProjectIn**: `{"name": "Cats"}`. Only `name`; any other field, `path`
included, is `422`.

**Project**

```json
{"id": "01JA…", "name": "Cats", "path": "/home/ana/aquarela/Cats", "created_at": 1730000000000, "updated_at": 1730000000000}
```

**ProjectSummary**: `Project` plus

```json
{"image_counts": {"todo": 120, "in_progress": 3, "in_review": 0, "done": 40},
 "edited_at": 1730000500000, "cover_image_id": "01JC…", "first_unlabeled_image_id": "01JC…"}
```

| Field                      | Notes                                                                  |
| -------------------------- | ---------------------------------------------------------------------- |
| `path`                     | Read-only absolute path of the project folder; never changes           |
| `updated_at`               | Changes only on rename                                                 |
| `image_counts`             | Every status present                                                   |
| `edited_at`                | Latest `updated_at` of the project, its images and its annotations     |
| `cover_image_id`           | First image by `id`, or `null`                                         |
| `first_unlabeled_image_id` | First image by `id` with status `todo` or `in_progress`, or `null`     |

Rules:

- List is oldest first.
- `name` is trimmed, cannot be blank, and is unique ignoring case. `PATCH`
  compares only with other projects, so a case-only rename works.
- `POST` creates the project's own empty folder in the projects root
  (`~/aquarela`, or `AQUARELA_PROJECTS_DIR`). The folder is named after the
  project, cleaned for the file system (`project` if nothing valid is left),
  and gets ` 2`, ` 3`… when the name exists on disk; an existing folder is
  never reused. If the root or folder cannot be created, `500 storage_error`
  and nothing is created.
- Images exist only when added through the API. Files copied into the folder
  by hand are not listed; an image whose file was removed by hand keeps its
  row, and its `file` answers `404`.
- `DELETE` moves the folder to the OS trash (or into `AQUARELA_TRASH_DIR` when
  set) and removes the project's thumbnails. If the move fails,
  `500 storage_error` and nothing changes.

## Classes

| Method | Path                                    | Request    | Response  | Errors                                   |
| ------ | --------------------------------------- | ---------- | --------- | ---------------------------------------- |
| GET    | `/api/projects/{pid}/classes`           | —          | `Class[]` | 404                                      |
| POST   | `/api/projects/{pid}/classes`           | `ClassIn`  | `Class`   | 404, 409 `name_taken`/`key_taken`, 422   |
| PATCH  | `/api/projects/{pid}/classes/{cid}`     | `ClassPatch` | `Class` | 404, 409 `name_taken`/`key_taken`, 422   |
| DELETE | `/api/projects/{pid}/classes/{cid}?with_labels=false\|true` | — | 204 | 404, 409 `class_in_use`, 422 |

**Class**

```json
{"id": "01JA…", "name": "cat", "color": "#e86a92", "key": "1", "position": 0, "shapes": 34}
```

| Field      | Type             | In `POST`                     | In `PATCH`                    | Notes                                   |
| ---------- | ---------------- | ----------------------------- | ----------------------------- | --------------------------------------- |
| `name`     | string           | required                      | optional                      | Trimmed, not blank or `null`, unique ignoring case; case kept as typed |
| `color`    | `#rrggbb`        | optional, default from palette | optional                     | Any case in, lowercase out; not `null`  |
| `key`      | `"1"`–`"9"` or `null` | optional, default lowest free digit or `null` | optional, `null` removes | Unique in the project; keys are never swapped |
| `position` | integer ≥ 0      | —                             | optional                      | Index in the panel                      |
| `shapes`   | integer          | read-only                     | ignored                       | Saved shapes of any type using the class |
| `id`       | ULID             | read-only                     | ignored                       |                                         |

Rules:

- List is in `position` order. Positions are always `0` to `n - 1`. A new
  class goes last; setting `position` moves it there and shifts the others;
  past the end means last; deleting shifts the rest up.
- `PATCH` ignores unknown fields, so a client can send back what it read.
  Renaming a class to its own name with another case works.
- Default `color` is the first of this palette no class uses now; when all
  are used it is the one at index `n % 10`, `n` being the current class count:
  `#e86a92`, `#4f9dde`, `#f2a93b`, `#3fb68b`, `#9b6ad6`, `#e5533d`, `#2bb3c0`,
  `#c4b43a`, `#d35fb7`, `#7a8a99`.
- An explicit `"key": null` in `POST` creates the class with no key.
- `DELETE` without `with_labels` (or `false`) on a class in use answers
  `409 class_in_use` with `details: {"shapes": n, "images": m}` and deletes
  nothing.
- `DELETE …?with_labels=true` deletes the class and its shapes from every
  image in one transaction. Each affected image's annotation `version` goes up
  by 1; statuses never change. Any other value of `with_labels` is `422`.
- Creating a class and saving the shape that uses it are separate requests:
  create the class first, then `PUT` the annotations with its `id`.

## Images

```
GET    /api/projects/{pid}/images?status=todo&cursor=…&limit=100&include=shapes
                                      {items: [{id, name, width, height, status}], next}
POST   /api/projects/{pid}/images     Add image files  (multipart/form-data, field files)
GET    /api/images/{iid}/file         The original file
GET    /api/images/{iid}/thumbnail    A small JPEG of the image, for the grid
PATCH  /api/images/{iid}              Change status  {status}
```

- `status` is one of `todo`, `in_progress`, `in_review`, `done`. New images
  start as `todo`. Without `status` the list returns every image.
- `name` is the file name inside the project folder.
- Images are listed in the order they were added, by `id`. The images of one
  request keep the order in which their files were sent.
- `limit` goes from 1 to 1000 and is 100 by default.
- `next` is the cursor for the following page, or `null` on the last page.
  Pass it back as `cursor` without changing it. Cursors stay fast with 100,000
  images.
- `PATCH` answers with the image. `file` answers `404 not_found` when the file
  is no longer on disk.
- `include` is optional. Its only value is `shapes`, in lowercase, given
  once. With it, every item also has `shapes`, the image's shapes exactly as
  `GET /api/images/{iid}/annotations` returns them, in the order they were
  saved, `[]` when it has none. Items carry no `version`; the canvas reads it
  from the annotations endpoint. `include` changes nothing else: the same
  items, order, `status` filter, `limit` and `next`, and a cursor from a
  request with `include` works without it and the other way around. The
  project page uses it to draw the boxes of a whole page of thumbnails in one
  request.
- An empty `include`, a repeated one, another letter case, a list such as
  `shapes,status` or any other value answers `422 invalid_request`, as do an
  invalid `status`, `limit` or `cursor`. They share one code, so their order
  does not matter. A missing project answers `404 not_found` before any of
  them.

### Thumbnails

`GET /api/images/{iid}/thumbnail` answers `200` with a JPEG
(`Content-Type: image/jpeg`) of the whole image, as the browser shows it.

- **Orientation.** It follows `width` and `height`, which already apply EXIF
  orientation (see [Size and orientation](#size-and-orientation)). A JPEG
  stored 400 by 200 with orientation 6 has `width` 200 and `height` 400, and
  its thumbnail is 192 by 384, turned 90 degrees clockwise; orientation 8
  turns it counterclockwise. A shape at `x * thumbnail width / width` lands
  on the same spot.
- **Size.** When the longer of `width` and `height` is over 384, both are
  multiplied by `384 / longer side` and rounded to the nearest integer, halves
  up, with a minimum of 1. Otherwise the size stays the same. So 1000 by 500
  gives 384 by 192, and 10000 by 3 gives 384 by 1. The size is exact.
- **Colors.** The JPEG is always 8-bit RGB, whatever the original: grayscale,
  palette, 16-bit and CMYK images are converted. A 16-bit value is divided
  by 256, so 32768 becomes 128. CMYK becomes RGB as red `(255 - C) * (255 - K) /
  255`, and likewise green from `M` and blue from `Y`, so `K` 255 is black. Transparent and partly
  transparent pixels are blended over white, so a channel `c` with opacity
  `a` (0 to 1) becomes `c * a + 255 * (1 - a)`. An animated WebP shows its
  first frame. JPEG is lossy, so tests compare the color of a plain area
  within 10 per channel.
- **Errors.** It answers `404 not_found` when the image does not exist or its
  file is no longer on disk, even if a thumbnail was made before. When the
  file is there but is not a readable image, it answers `404 not_found` too.
  Replacing or damaging a file by hand after its thumbnail was made is not
  covered: the answer may be the old thumbnail or `404`.
- **Caching.** An image's file never changes, so neither does its thumbnail.
  The response has `Cache-Control: private, max-age=31536000, immutable`,
  and the browser asks for each thumbnail once. That header is the only
  observable part of caching.
- **Where they are kept.** The core keeps each thumbnail it makes in its own
  cache, `~/.aquarela/cache/thumbnails/<project id>/`, or under
  `AQUARELA_CACHE_DIR` when set, never inside a project folder or any other
  folder of the user. Deleting a project removes its thumbnails; when that
  fails, the project is still deleted. When the cache cannot be written, the
  thumbnail is still sent. When and how thumbnails are made, kept and
  removed is not observable, and tests have no seam into it. Tests set
  `AQUARELA_CACHE_DIR` only so they never write into the real home folder.

### Adding images

`POST /api/projects/{pid}/images` takes a `multipart/form-data` body with one
or more parts named `files`, each holding one image file. It copies each
accepted file into the project folder and creates its row, so an image never
exists without its file. Each file is accepted or rejected on its own: one bad
file does not stop the others.

It answers `200`, even when every file was rejected, with the images it added
and the files it rejected, both in the order they were sent:

```json
{
  "added":  [{"id": "01JC…", "name": "dog.jpg", "width": 1920, "height": 1080, "status": "todo"}],
  "failed": [{"file": "notes.txt", "error": {"code": "unsupported_file", "message": "…"}}]
}
```

- Items of `added` have the shape of the image list, so the canvas can show
  them without another request. Every new image is `todo`, so the project's
  `todo` count goes up by the length of `added`.
- `file` in `failed` is the part's file name exactly as it was sent, before
  any cleaning, so the app can show the user which of their files failed. It
  is `""` when the part had no file name.
- The images added by one request get increasing `id`s in the order their
  files were sent, even within the same millisecond, so the list shows them
  in that order.
- The app sends a large drop, such as a few hundred images, as several
  requests one after another and shows progress between them. A failed
  request does not undo the earlier ones.

#### Limits

A request holds at most 100 files, and a file at most 100 MB (104,857,600
bytes). Tests lower them with `AQUARELA_MAX_UPLOAD_FILES` and
`AQUARELA_MAX_UPLOAD_BYTES`, read when the app starts. They are not meant for
users.

An image may have at most 178,956,970 pixels (width times height), so a
20,000 by 8,900 drone photo fits. The size is read from the file's header,
without decoding the pixels, so a file that claims more is rejected without
being unpacked.

#### Order of checks

The whole request is rejected, and nothing is added, by the first of these
that applies:

1. `400 invalid_host`, see [Host and origin](#host-and-origin).
2. `403 invalid_origin`, see [Host and origin](#host-and-origin).
3. `404 not_found` when the project does not exist.
4. `422 invalid_request` when the body is not `multipart/form-data`, has a
   part not named `files`, has no `files` part, or has more files than the
   limit.
5. `500 storage_error` when the project folder is missing or is not a folder.

Each file is then checked in order, and the first rule it breaks puts it in
`failed` with that code:

1. `file_too_large` when it is over the size limit.
2. `unsupported_file` when its name is empty after cleaning (see below), or
   it is not a readable image whose extension matches its format:
   - Formats: JPEG (`.jpg`, `.jpeg`), PNG (`.png`), WebP (`.webp`) and BMP
     (`.bmp`), with the extension in any letter case. The format is read from
     the bytes, never from the extension or the part's `Content-Type`.
   - Readable means the header gives a width and height of at least 1 pixel
     and at most the pixel limit, and the whole image decodes. An empty,
     truncated or damaged file is unsupported.
   - An animated WebP is accepted, and only its first frame is labeled.
3. `name_taken` when the cleaned name is already used, ignoring letter case,
   by an image of the project, by any file or folder in the project folder,
   or by an earlier file of the same request. This holds for every project,
   including those linked to a folder the user already had. Aquarela never
   overwrites or renames a file.
4. `storage_error` when the file cannot be written, for example because the
   disk is full.

#### Names

The image `name` is the part's file name, cleaned in this order:

1. Only the text after the last `/` or `\` is kept, so every image sits
   directly in the project folder, never in a subfolder.
2. It is converted to Unicode NFC, so the same name typed on macOS and on
   Linux is the same name.
3. `/ \ : * ? " < > |` and control characters become `-`.
4. Leading and trailing spaces and dots are removed.
5. The extension is the text after the last dot, so `scan.tar.jpg` has
   extension `jpg` and stem `scan.tar`. When the stem is longer than 100
   characters (Unicode code points), it is cut to 100 and its trailing
   spaces and dots are removed.
6. When the stem is empty, or the text before its first dot is a reserved
   Windows name (`CON`, `PRN`, `AUX`, `NUL`, `COM1` to `COM9`, `LPT1` to
   `LPT9`) in any letter case, the stem becomes `image`.

A name with no dot after step 4, such as `""`, `.` or `photo`, has no valid
extension and is `unsupported_file`.

#### Size and orientation

The file is stored byte for byte, without being recompressed. `width` and
`height` are the size the browser shows. For a JPEG whose EXIF orientation is
5, 6, 7 or 8 (turned by 90 degrees) they are swapped from the stored pixels.
Orientations 1 to 4, missing or unreadable EXIF, and the other formats keep
the stored size. EXIF that cannot be read never rejects the file.

#### What is not observable

A file is written under a temporary name in the project folder and renamed
once complete, and its row is committed right after. When the row cannot be
saved, the file is removed and the file fails with `storage_error`. Two
requests adding the same name at once can never both succeed: one gets
`name_taken`. When the client disconnects mid-request, files already renamed
keep their rows, and nothing else is kept. Temporary names start with
`.aquarela-` and are never listed. Tests do not need to observe these steps
and have no seam into them; they are the builder's duty.

## Annotations

```
GET    /api/images/{iid}/annotations  {version, shapes}
PUT    /api/images/{iid}/annotations  Replace all shapes  {version, shapes}
```

`version` is an integer. An image with no annotations yet answers
`{"version": 0, "shapes": []}`.

`PUT` sends the `version` it last read. If someone saved in between, the
server answers `409 version_conflict` and the client reloads. On success the
server answers `{"version": …}` with the new version, which is the old one plus
1.

A shape is a box, a polygon or a point, with `class_id` set to a class ID:

```json
{"id": "01JB…", "class_id": "01JA…", "type": "box", "x": 120, "y": 80, "w": 64, "h": 40}
{"id": "01JB…", "class_id": "01JA…", "type": "polygon", "points": [[10, 20], [40, 22], [30, 60]]}
{"id": "01JB…", "class_id": "01JA…", "type": "point", "x": 300, "y": 210}
```

A `PUT` is rejected with `422 invalid_request`, and nothing is saved, when any
shape breaks these rules:

- `id` is a non-empty string, unique among the image's shapes. The client
  creates it.
- `class_id` is a class of the image's project.
- Every coordinate is a number from 0 to the image's width or height,
  both included. A box must fit whole, so `x + w` and `y + h` stay inside too.
- A box has `w` and `h` greater than 0. A polygon has at least 3 points.
- A shape has only the fields of its type. Unknown fields are rejected.

The body itself must have an integer `version` and a `shapes` list, or the
server answers `422 invalid_request`. Checks run in this order: `404
not_found` if the image does not exist, then `422 invalid_request` for the
body and its shapes, then `409 version_conflict` if `version` is not the
current one, whether lower or higher. `GET` returns the shapes in the order
they were saved.

In v0.2 live collaboration adds a WebSocket at `/api/images/{iid}/sync` that
carries Yjs updates. The rest of the API stays the same.

## Export

```
GET    /api/projects/{pid}/export?format=yolo|coco    Download a .zip
```

