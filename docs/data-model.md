# Data model

Version 0.1, stored in SQLite. The schema also runs on Postgres: IDs are text
(ULIDs), times are integers (Unix milliseconds) and JSON is text (JSONB on
Postgres).

```sql
CREATE TABLE projects (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  type        TEXT NOT NULL
              CHECK (type IN ('detection', 'segmentation', 'classification')),
  root_path   TEXT NOT NULL,              -- folder that holds the images
  owns_folder BOOLEAN NOT NULL DEFAULT FALSE, -- Telescope created root_path
  created_at  INTEGER NOT NULL,
  updated_at  INTEGER NOT NULL
);

CREATE UNIQUE INDEX projects_owned_folder ON projects (root_path)
  WHERE owns_folder;

CREATE TABLE classes (
  id          TEXT PRIMARY KEY,
  project_id  TEXT NOT NULL REFERENCES projects ON DELETE CASCADE,
  name        TEXT NOT NULL,
  color       TEXT NOT NULL,              -- '#e86a92'
  hotkey      TEXT,                       -- '1' to '9'
  position    INTEGER NOT NULL,           -- order in the panel
  UNIQUE (project_id, name),
  UNIQUE (project_id, hotkey)
);

CREATE TABLE images (
  id          TEXT PRIMARY KEY,
  project_id  TEXT NOT NULL REFERENCES projects ON DELETE CASCADE,
  rel_path    TEXT NOT NULL,              -- file name inside root_path
  width       INTEGER NOT NULL,
  height      INTEGER NOT NULL,
  status      TEXT NOT NULL DEFAULT 'todo'
              CHECK (status IN ('todo', 'in_progress', 'in_review', 'done')),
  created_at  INTEGER NOT NULL,
  updated_at  INTEGER NOT NULL,
  UNIQUE (project_id, rel_path)
);

CREATE INDEX images_page ON images (project_id, status, id);

CREATE TABLE annotations (
  image_id    TEXT PRIMARY KEY REFERENCES images ON DELETE CASCADE,
  version     INTEGER NOT NULL,           -- goes up on every save
  shapes      TEXT NOT NULL,              -- JSON array of shapes (see api.md)
  class_id    TEXT REFERENCES classes,    -- image's class (classification), NO ACTION
  updated_at  INTEGER NOT NULL
);

CREATE INDEX annotations_class ON annotations (class_id)
  WHERE class_id IS NOT NULL;
```

## Decisions

- **One JSON document of shapes per image**, not one row per shape. It matches
  the `PUT` in the API, and in v0.2 each image's Yjs document becomes the
  source of truth, so a shapes table would only be a copy to keep in sync.
- **Adding an image copies its file into the project folder.** The row stores
  only the file name, in `rel_path`, and is written together with the file, so
  a row never points to a file Telescope did not write. Images sit directly in
  the folder, with no subfolders.
- **Image names are unique ignoring letter case in the API, not in the
  schema.** Case-insensitive file systems, such as the default on macOS and
  Windows, would otherwise let two names share one file. `UNIQUE (project_id,
  rel_path)` stays as the exact-case guard.
- **Telescope only deletes folders it created.** `owns_folder` is true for
  every project created from the app. The migration that adds it leaves every
  existing project false, since earlier versions only linked folders the user
  already had, so deleting one of those never touches the user's files.
  Ownership is stored, not derived from the projects root, because the root can
  change and an old project may point inside it.
- **A project's type is a checked text column, fixed after creation.** Text
  plus `CHECK` runs the same on SQLite and Postgres and grows with one
  migration, where a Postgres enum would not. It has no default, so the API
  always states it. The migration that adds it fills every existing project
  with `detection`, since they only hold boxes, through a temporary server
  default it drops afterwards. Nothing indexes it: no query filters by type.
  Existing projects keep their id, name, folder and images. Migrations are
  Alembic revisions `0001`, `0002`, `0003`…, so a test upgrades an empty
  SQLite file to `0002`, inserts rows, upgrades to `head` and reads them.
- **`root_path` is absolute and resolved**, so it stays valid when the projects
  root changes.
- **An owned folder belongs to one project.** `projects_owned_folder` makes the
  path unique among owned projects, so deleting one can never remove another
  project's images. Old projects that share a folder are kept, so the path is
  not unique for them.
- **Project names are unique in the API, not in the schema.** Old projects may
  share a name, and case folding differs between SQLite and Postgres.
- **Class names are unique ignoring letter case in the API.** The schema's
  `UNIQUE (project_id, name)` stays as the exact-case guard, since case
  folding differs between SQLite and Postgres.
- **A class in use is deleted only with its labels on request.** A plain
  delete answers `409`, and `?with_labels=true` removes its shapes from the
  annotations in the same transaction, so labels are never lost by accident
  and no shape points to a missing class.
- **An image's class is a column of its annotations row**, not a shape and
  not a column of `images`. It is saved, versioned and cleared with the
  shapes by the same `PUT`, and in v0.2 it moves into the same Yjs document.
  The foreign key makes a class delete fail rather than drop a label;
  `with_labels` clears it first. It is `NO ACTION`, not `RESTRICT`, so a
  project delete, which cascades to both classes and annotations in one
  statement, still passes on SQLite and Postgres. The class belongs to the
  image's project because the `PUT` checks it, as it does for shapes: a
  composite key would need `project_id` copied into `annotations`, and a
  class never changes project. `annotations_class` is partial, since boxes
  and polygons leave it `NULL`, and serves the key check and the per-class
  image count, the images with that `class_id` or with shapes using it,
  each counted once. Migration `0004` adds the column `NULL` with a named key
  through `batch_alter_table`, since SQLite cannot add a constraint in place.
- **Thumbnails are files, not rows.** They are a cache that can be rebuilt
  from the original, kept in Telescope's own cache folder per project id, not
  in the user's folders, so the schema does not change.
- **The image list with shapes joins `annotations` by its primary key**, one
  page at a time, so the grid gets its boxes without one request per image
  and without a new index.
- **`images_page`** lets the image list page by cursor and filter by status
  without scanning the whole table.

## Added in v0.2

```
users        (id, name, email, password_hash, created_at)
members      (project_id, user_id, role)        -- owner, labeler, reviewer
reviews      (id, image_id, reviewer_id, decision, comment, created_at)
images       + assignee_id
annotations  + ydoc BLOB                        -- Yjs document state
```
