<h1 align="center">Telescope</h1>

<p align="center">Label your images for computer vision and build datasets. Your data never leaves your machine.</p>

<p align="center">
  <img src="docs/demo.gif" alt="Telescope labeling blueberry images" width="100%">
</p>

Telescope is an open source data labeling tool. It runs local first, syncs through a server you host yourself, and works with any AI model. No paid tiers, no locked features.

## Usage

```bash
telescope
```

This opens Telescope at http://localhost:8080, where you create projects and
add images. Use `--port` to pick another port and `--no-browser` to skip
opening the browser. Each project's images live in its own folder under
`~/telescope`, and the database in `~/.telescope/telescope.db`.

Early development. See the [roadmap](ROADMAP.md) for what comes next and
[CONTRIBUTING.md](CONTRIBUTING.md) to propose ideas or report bugs.
