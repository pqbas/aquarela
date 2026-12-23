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
| `class_in_use`     | 409    | Deleting a class that some shape or image uses                 |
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
| PATCH  | `/api/projects/{pid}` | `ProjectPatch` | `Project`     | 404, 409 `name_taken`, 422   |
| DELETE | `/api/projects/{pid}` | —             | 204            | 404, 500                     |

**ProjectIn**: `{"name": "Cats", "type": "detection"}`. Both required.

**ProjectPatch**: `{"name": "Cats"}`. Only `name`, required, so `{}` is `422`.

Any other field, `path` included and `type` in `PATCH`, is `422`.

**Project**

```json
{"id": "01JA…", "name": "Cats", "type": "detection", "path": "/home/ana/telescope/Cats", "created_at": 1730000000000, "updated_at": 1730000000000}
```

**ProjectSummary**: `Project` plus

```json
{"image_counts": {"todo": 120, "in_progress": 3, "in_review": 0, "done": 40},
 "edited_at": 1730000500000, "cover_image_id": "01JC…", "first_unlabeled_image_id": "01JC…"}
```

| Field                      | Notes                                                                  |
| -------------------------- | ---------------------------------------------------------------------- |
| `type`                     | `detection`, `segmentation` or `classification`; set on create, never changes |
| `path`                     | Read-only absolute path of the project folder; never changes           |
| `updated_at`               | Changes only on rename                                                 |
| `image_counts`             | Every status present                                                   |
| `edited_at`                | Latest `updated_at` of the project, its images and its annotations     |
| `cover_image_id`           | First image by `id`, or `null`                                         |
| `first_unlabeled_image_id` | First image by `id` with status `todo` or `in_progress`, or `null`     |

Rules:

- List is oldest first.
- `type` is matched exactly and never trimmed or folded: missing, `null`,
  `""`, a non-string, another case or surrounding spaces are `422`. Projects
  created before types existed are `detection`. Every response that has a
  project shows the same `type`.
- Checks run `404`, then `422`, then `409`, then `500`; a failed request
  changes nothing, so a failed `POST` creates no project and no folder, and a
  failed `PATCH` leaves `updated_at` as it was.
- `PATCH` with `type`, alone, with `name` or equal to the current type, is
  `422`.
- The type decides how its images are labeled: `detection` with boxes,
  `segmentation` with polygons, `classification` with one class per image and
  no shapes. See Annotations.
- `name` is trimmed, cannot be blank, and is unique ignoring case. `PATCH`
  compares only with other projects, so a case-only rename works.
- `POST` creates the project's own empty folder in the projects root
  (`~/telescope`, or `TELESCOPE_PROJECTS_DIR`). The folder is named after the
  project, cleaned for the file system (`project` if nothing valid is left),
  and gets ` 2`, ` 3`… when the name exists on disk; an existing folder is
  never reused. If the root or folder cannot be created, `500 storage_error`
  and nothing is created.
- Images exist only when added through the API. Files copied into the folder
  by hand are not listed; an image whose file was removed by hand keeps its
  row, and its `file` answers `404`.
- `DELETE` moves the folder to the OS trash (or into `TELESCOPE_TRASH_DIR` when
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
{"id": "01JA…", "name": "cat", "color": "#e86a92", "key": "1", "position": 0, "shapes": 34, "images": 12}
```

| Field      | Type             | In `POST`                     | In `PATCH`                    | Notes                                   |
| ---------- | ---------------- | ----------------------------- | ----------------------------- | --------------------------------------- |
| `name`     | string           | required                      | optional                      | Trimmed, not blank or `null`, unique ignoring case; case kept as typed |
| `color`    | `#rrggbb`        | optional, default from palette | optional                     | Any case in, lowercase out; not `null`  |
| `key`      | `"1"`–`"9"` or `null` | optional, default lowest free digit or `null` | optional, `null` removes | Unique in the project; keys are never swapped |
| `position` | integer ≥ 0      | —                             | optional                      | Index in the panel                      |
| `shapes`   | integer          | read-only                     | ignored                       | Saved shapes of any type using the class |
| `images`   | integer          | read-only                     | ignored                       | Images using the class, by shapes, as their `class_id` or both; each counted once |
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
  `409 class_in_use` with `details: {"shapes": n, "images": m}`, the class's
  counts, and deletes nothing.
- `DELETE …?with_labels=true` deletes the class, its shapes from every image
  and sets `class_id` to `null` where it was the image's class, in one
  transaction. Each affected image's annotation `version` goes up by exactly 1,
  even when it lost shapes and its class; statuses never change. Any other
  value of `with_labels` is `422`.
- Creating a class and saving the shape that uses it are separate requests:
  create the class first, then `PUT` the annotations with its `id`.

## Images

| Method | Path                               | Request                         | Response        | Errors                 |
| ------ | ---------------------------------- | ------------------------------- | --------------- | ---------------------- |
| GET    | `/api/projects/{pid}/images`       | query `status`, `cursor`, `limit`, `include` | `{items: Image[], next}` | 404, 422 |
| POST   | `/api/projects/{pid}/images`       | multipart, one or more `files` parts | 200 `AddResult` | see Adding images |
| GET    | `/api/images/{iid}/file`           | —                               | Original file   | 404                    |
| GET    | `/api/images/{iid}/thumbnail`      | —                               | JPEG            | 404                    |
| PATCH  | `/api/images/{iid}`                | `{"status": "done"}`            | `Image`         | 404, 422               |

**Image**

```json
{"id": "01JC…", "name": "dog.jpg", "width": 1920, "height": 1080, "status": "todo"}
```

- `status`: `todo` (default for new images), `in_progress`, `in_review`, `done`.
- `name`: file name inside the project folder.
- `width`, `height`: size as the browser shows it. For JPEGs with EXIF
  orientation 5 to 8 they are swapped from the stored pixels.
- With `include=shapes` each item also has `shapes`; with `include=labels` it
  has `shapes` and `class_id`. Both are as returned by `GET …/annotations`
  (`[]` and `null` when none), with no `version`. The grid of a
  classification project uses `include=labels`.

Rules for the list:

- Ordered by `id`, which is the order images were added.
- `status` filters; without it every image is returned.
- `include` accepts only `shapes` or `labels`, exactly once, lowercase. It
  changes nothing else, and cursors work with or without it.
- `404 not_found` for a missing project comes before any `422`.

### Thumbnails

- `image/jpeg`, 8-bit RGB, of the whole image with EXIF orientation applied.
  Longer side scaled to 384 when larger, never upscaled, so a shape at
  `x * thumb_width / width` lands on the same spot. Transparency is blended
  over white; animated WebP shows its first frame.
- `Cache-Control: private, max-age=31536000, immutable`.
- `404 not_found` when the image does not exist, its file is gone, or the
  file is not a readable image.
- Thumbnails are cached under `~/.telescope/cache/thumbnails/` (or
  `TELESCOPE_CACHE_DIR`), never in a user folder.

### Adding images

**AddResult** (always `200`, even when every file failed; both lists keep the
order the files were sent):

```json
{
  "added":  [{"id": "01JC…", "name": "dog.jpg", "width": 1920, "height": 1080, "status": "todo"}],
  "failed": [{"file": "notes.txt", "error": {"code": "unsupported_file", "message": "…"}}]
}
```

- `added` items are `Image`, all `todo`, with increasing `id`s in send order.
- `failed[].file` is the part's file name exactly as sent, `""` if none.
- Each file is accepted or rejected on its own. Telescope never overwrites or
  renames a file. Large drops are sent as several requests; a failed request
  does not undo earlier ones.
- Limits: 100 files per request, 100 MB (104,857,600 bytes) per file,
  178,956,970 pixels per image. `TELESCOPE_MAX_UPLOAD_FILES` and
  `TELESCOPE_MAX_UPLOAD_BYTES` lower the first two (read at startup, for tests).

Whole request rejected, nothing added, by the first that applies:

1. `400 invalid_host`, `403 invalid_origin`.
2. `404 not_found`: project does not exist.
3. `422 invalid_request`: not multipart, a part not named `files`, no `files`
   part, or too many files.
4. `500 storage_error`: project folder missing or not a folder.

Then each file goes to `failed` with the first rule it breaks:

1. `file_too_large`: over the size limit.
2. `unsupported_file`: not a readable JPEG (`.jpg`, `.jpeg`), PNG, WebP or BMP
   whose extension (any case) matches the format read from the bytes; empty,
   truncated, damaged, 0-pixel or over the pixel limit; or a name with no
   extension after cleaning.
3. `name_taken`: the cleaned name, ignoring case, is already an image of the
   project, a file or folder in its folder, or an earlier file of the request.
4. `storage_error`: the file cannot be written.

Name cleaning: keep the text after the last `/` or `\`, normalize to NFC,
replace `/ \ : * ? " < > |` and control characters with `-`, trim spaces and
dots, cut the stem (before the last dot) to 100 characters, and use `image`
as the stem when it is empty or a reserved Windows name (`CON`, `NUL`,
`COM1`…). Files are stored byte for byte.

## Annotations

| Method | Path                            | Request        | Response                 | Errors                            |
| ------ | ------------------------------- | -------------- | ------------------------ | --------------------------------- |
| GET    | `/api/images/{iid}/annotations` | —              | `Annotations`            | 404                               |
| PUT    | `/api/images/{iid}/annotations` | `Annotations`  | `{"version": n}`         | 404, 422, 409 `version_conflict`  |

**Annotations**: `{"version": 3, "class_id": "01JA…", "shapes": [Shape, …]}`.
An image with none answers `{"version": 0, "class_id": null, "shapes": []}`.
`class_id` is the image's class in a classification project and always `null`
in the other types; in `PUT` it is optional and missing means `null`.

**Shape**, one of:

```json
{"id": "01JB…", "class_id": "01JA…", "type": "box", "x": 120, "y": 80, "w": 64, "h": 40}
{"id": "01JB…", "class_id": "01JA…", "type": "polygon", "points": [[10, 20], [40, 22], [30, 60]]}
```

| Project type     | Shapes    | `class_id`         |
| ---------------- | --------- | ------------------ |
| `detection`      | `box`     | `null`             |
| `segmentation`   | `polygon` | `null`             |
| `classification` | none      | a class or `null`  |

A polygon's `points` are `[x, y]` pairs in image pixels, in drawing order,
closed implicitly from the last point to the first, which is not repeated.
Crossing edges, repeated non-consecutive points, collinear points and zero area
are allowed.

Rules:

- Setting, changing and clearing an image's class are a `PUT` with the new
  `class_id`, or `null`. Statuses never change with a `PUT`.
- `PUT` replaces all shapes and `class_id` and sends the `version` it last
  read; success returns that version plus 1, `"shapes": []` included. Any other
  version (lower or higher) is `409 version_conflict`, and the client reloads.
- Checks run `404`, then `422`, then `409`. On `422` nothing is saved.
- `422 invalid_request` when the body lacks an integer `version` or a
  `shapes` list, has a `class_id` the project type does not accept (table
  above) or that is not a class of the image's project, or any shape in it
  breaks these. Every broken rule gives the
  same error, which does not say which shape or rule failed.
  - Exactly the fields of its model above, no more, none `null`.
  - `type` is a string the project accepts (table above), so any shape in a
    classification project is `422`.
  - `id` is a non-empty string, unique in the image, created by the client.
  - `class_id` is a class of the image's project.
  - Every coordinate is a finite JSON number (not a boolean) within
    `0..width` and `0..height`, inclusive; a box fits whole (`x + w`,
    `y + h` inside).
  - A box has `w > 0` and `h > 0`.
  - `points` is a list of 3 to 1000 lists of exactly 2 coordinates, and no
    two consecutive points (last and first included) are equal by value.
- Coordinates are stored as sent with no rounding; `GET` returns numbers of
  equal value, so `10` may come back as `10.0`.
- Shapes stored before these rules (a box in a segmentation project, a
  `point`) are treated like any stored shape: `GET`, `include`, class
  counts, `class_in_use` and `with_labels` include them. A `PUT` whose body
  has any of them, whatever its `id`, is `422`, so the client removes them.
  Test seam: tests create them by writing the image's stored annotations JSON
  directly.
- Thumbnails show only the image; clients draw shapes over them.
- `GET` returns shapes in the order they were saved.

## Export

| Method | Path                                             | Response |
| ------ | ------------------------------------------------ | -------- |
| GET    | `/api/projects/{pid}/export?format=yolo\|coco`   | `.zip`   |

Classification projects are not covered by export yet.
