# Roadmap

Where Telescope is going. Finished work moves to the [changelog](CHANGELOG.md).
The reasons behind each step are in the [design doc](DESIGN.md). Each item
links to its issue, and the issues of a version are grouped in a
[milestone](https://github.com/pqbas/telescope/milestones).

## v0.1. Label alone, locally

- [x] Image canvas with pan, zoom and boxes
- [x] [API](docs/api.md) and [data model](docs/data-model.md)
- [x] Server skeleton and CI ([#3](https://github.com/pqbas/telescope/issues/3))
- [x] SQLite schema ([#4](https://github.com/pqbas/telescope/issues/4))
- [x] Projects and classes API ([#5](https://github.com/pqbas/telescope/issues/5))
- [x] Images API ([#6](https://github.com/pqbas/telescope/issues/6))
- [x] Annotations API ([#7](https://github.com/pqbas/telescope/issues/7))
- [x] Web app connected to the API ([#8](https://github.com/pqbas/telescope/issues/8))
- [x] Web app served from the binary ([#9](https://github.com/pqbas/telescope/issues/9))
- [x] Projects home page ([#32](https://github.com/pqbas/telescope/issues/32))
- [x] Add images from the app ([#52](https://github.com/pqbas/telescope/issues/52))
- [x] Create and edit classes from the app ([#69](https://github.com/pqbas/telescope/issues/69))
- [x] Project types: detection, segmentation, classification ([#88](https://github.com/pqbas/telescope/issues/88))
- [x] Polygons for segmentation ([#89](https://github.com/pqbas/telescope/issues/89))
- [ ] Classification labeling ([#90](https://github.com/pqbas/telescope/issues/90))
- [ ] Export to YOLO and COCO
- [ ] Docker image and `uvx telescope`

## v0.2. Label together

- [ ] Live sync with Yjs over WebSocket
- [ ] Users, login and roles (owner, labeler, reviewer)
- [ ] Review flow (accept or request changes)
- [ ] Postgres for teams

## Later

- [ ] AI-assisted labeling with models running as separate services
- [ ] Large images loaded as tiles
- [ ] Pascal VOC export
