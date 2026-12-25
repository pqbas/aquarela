# Changelog

All notable changes to Telescope are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com) and versions follow
[Semantic Versioning](https://semver.org).

## [Unreleased]

### Fixed

- The first drag after switching tools draws a box or moves a point instead of being ignored.
- The canvas shows the image position, for example "2 / 3", when the image's file is missing.

### Added

- `scripts/record-demo.py` records the README demo in an isolated copy of the app, and the demo shows the Telescope name.
- The README opens with a demo GIF of Telescope.
- The README title and tagline are centered above the demo.
- Design the image class for classification projects in the API and the data model, with class counts, filters and deletion rules (#90).
- A segmentation project that still has boxes shows them dashed with a note and a `Delete boxes` button, and the polygon tool waits until they are gone.
- Segmentation projects label images with polygons. Click to place points, close the polygon on its first point or with Enter, pick its class on the shape, and drag points, add points from the edge handles or delete them to edit it.
- The labeling tools follow the project type. Detection keeps the box tool, segmentation and classification show no box tool, and classification says its tools are coming soon.
- Annotations accept polygons, and each project type accepts only its own shapes: boxes in detection, polygons in segmentation and none in classification. Points are no longer accepted, while shapes saved before stay readable.

- Design polygons and shape rules per project type in the API: detection accepts only boxes, segmentation only polygons, classification no shapes yet, and points are removed.
- Projects have a type, detection, segmentation or classification, required when created and fixed afterwards. Existing projects become detection.
- Choose the project type, detection, segmentation or classification, when creating a project, and see it as a pill on the home cards and in the project header.
- Design project types in the API and data model: detection, segmentation or classification, chosen when a project is created and fixed afterwards, with existing projects becoming detection.
- After drawing a box, a class select appears on it to pick a class or type a new name, which creates the class on the spot. A project with no classes can start labeling, and the canvas links to the Classes tab.
- Classes can be recolored, given a hotkey, reordered by dragging or from a menu, and deleted from the Classes tab. Deleting a class that labels use says how many labels and images it removes and asks first.
- A Classes tab on the project page lists the project's classes with their label counts, adds a class by name and renames it in place.
- Classes get a free palette color and hotkey when created from a name alone, show how many shapes use them, and can be deleted with their labels.
- Design the API to create and edit classes from the app: a class from a name alone with an assigned color and hotkey, per-class shape counts, and deleting a class with its labels after confirming.
- Drop images or whole folders on the project page to add them, with a highlighted drop zone in an empty project.
- Filter the project page by status with counts, keep the filter and the scroll when coming back from the canvas, and add images on the project page by the file picker or by dropping files. The canvas no longer adds images.
- Open an image from the project page at its own address, so reloading the canvas reopens the same image. The canvas links back to the project page, and Esc returns to the grid.
- A project page between the home and the canvas, with a grid of image thumbnails that shows each image's status and boxes and stays fast with thousands of images.
- Add images to a project from the app with a file picker, sent in batches with progress and a summary of the files that were not added.
- Design doc.
- Web app with the image canvas. It supports pan, zoom, boxes, classes and
  moving between images.
- API and data model for v0.1.
- Roadmap.
- API contract to browse local folders, refuse a folder that is already a
  project and only answer requests for this machine's host names.
- The core answers only requests whose `Host` is localhost (`400 invalid_host`).
- Creating a project refuses a folder that is already a project (`409
  path_taken`) and says why a path is not valid, instead of a `500` for an
  unreadable folder.
- The command line only starts the app. `GET /api/folders` and the folder
  argument are gone, and unknown API paths answer `404 not_found`.
- Creating a project takes only a name. Telescope creates its folder under
  `~/telescope` (`TELESCOPE_PROJECTS_DIR`), and project names are unique.
- Deleting a project sends the folder Telescope made for it to the system's
  trash (or `TELESCOPE_TRASH_DIR`).
- API contract for projects created by name, each in its own folder under
  `~/telescope`, with deletion sending that folder to the trash.
- API contract details for managed projects: folder naming steps, no folder
  scanning, `TELESCOPE_TRASH_DIR` and name rules on rename.
- Image thumbnails for the project grid, kept in Telescope's cache, and an
  option to list a page of images with their shapes in one request.
- API contract for the project page grid: image thumbnails with a long-lived
  cache and an option to list a page of images with their shapes.
- API contract to add images to a project from the app: multipart uploads into
  the project folder, per-file errors and a cross-site origin check.
- Requests that change data from another site's page answer `403
  invalid_origin`, so a cross-site form cannot add or change anything.
- `POST /api/projects/{pid}/images` adds JPEG, PNG, WebP and BMP files to a
  project's folder, reporting each rejected file on its own.
- New project button on the home page. It asks only for a name and opens the
  new project, which shows an empty state until it has images.
- Projects home page that lists every project with its image counts by status
  and opens any of them in the canvas.
- Projects in the API report when they were last edited, a cover image and
  their first unlabeled image.
- Contributing guide, issue and pull request templates, CI that builds the
  web app, and a check that PR titles follow Conventional Commits.
- Policy on AI tools and a 400 line limit for pull requests, checked in CI.
- Server skeleton in Python (FastAPI) with a health endpoint, checked in CI.
  It is the `telescope-labeler` package on PyPI.
- `telescope <folder>` command that opens a project for the folder and serves
  the web app, with `--port` and `--no-browser`.
- SQLite schema as Alembic migrations that run when the server starts.
- Project and class endpoints. Deleting a class that labels use answers 409.
- Image endpoints. Creating a project scans its folder for images, which can be
  listed by status with cursor pages, downloaded and moved between statuses.
- Annotation endpoints. Shapes are saved and read back per image, and a save
  with a stale version answers 409.
- The web app loads the project, images and labels from the API, saves labels
  after every change and changes the image status from the side panel.
- `GET /api/projects` returns the image counts of every project, and
  `telescope <folder>` opens that folder's project in the browser.
- The projects home page shares the header and left rail with the canvas, shows
  wide cards with a cover, edit time, progress bar and a link to the first
  unlabeled image, and has search, sorting and an empty state. Inter and
  JetBrains Mono ship with the app.

### Changed

- The README calls the project Canvas, its new name.
- The project is renamed from Aquarela to Telescope. The command is `telescope`, the packages are `telescope-labeler` on PyPI, npm and crates.io (they were `aquarela`), environment variables start with `TELESCOPE_`, the default data lives in `~/.telescope` and new project folders go under `~/telescope`. The repository is github.com/pqbas/telescope.
- `docs/api.md` is a compact reference, with endpoint tables, models defined once and short rules.
- The web app and CI use pnpm instead of npm. The release still publishes with
  npm for Trusted Publishing.
- Release workflow actions updated to versions that run on Node.js 24.
- The API doc now defines status codes, response bodies, validation rules,
  annotation versions and the list of error codes.
- The repository moved to github.com/pqbas/telescope.
- The Python core is split into `api` (routes) and `db` (engine, migrations,
  repositories) packages, with the command in `cli.py`.
- The Python core has a `domain` package with entities, repository contracts
  and errors. The API maps those errors to HTTP codes in one place.
- SQL repositories and a unit of work in `db/sql` implement those contracts
  with portable SQL and return domain objects.
- A service layer in `services` holds the business rules of projects,
  classes, images and annotations and works through the unit of work.
- Unit tests cover the services with in-memory fakes of the repositories.
- Project and image routes only parse the request, call a service and shape
  the response.
- Class and annotation routes go through the service layer too, and the old
  `db/repositories` modules are gone.
- The `telescope <folder>` tests run in-process and start a real command only for
  the command line and the exit code, so they take seconds instead of a minute.
- The tagline describes Telescope as a labeling tool for computer vision, not a
  paint app.

### Fixed

- The project page shows "Cannot reach the server" instead of loading forever when
  the core is down.
- The canvas no longer lets you draw a box in a project with no classes, and a
  failed save now shows a message instead of losing the box silently.

## [0.0.2] - 2026-10-25

### Added

- Drop images or whole folders on the project page to add them, with a highlighted drop zone in an empty project.

- Add images to a project from the app with a file picker, sent in batches with progress and a summary of the files that were not added.

- Release workflow that publishes to PyPI, npm and crates.io with Trusted
  Publishing.

## [0.0.1] - 2026-10-24

### Added

- Drop images or whole folders on the project page to add them, with a highlighted drop zone in an empty project.

- Add images to a project from the app with a file picker, sent in batches with progress and a summary of the files that were not added.

- Placeholder packages that reserve the name on PyPI, npm and crates.io.

[Unreleased]: https://github.com/pqbas/telescope/compare/v0.0.2...HEAD
[0.0.2]: https://github.com/pqbas/telescope/releases/tag/v0.0.2
