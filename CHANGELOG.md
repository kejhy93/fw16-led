# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Each release lists breaking changes first, then Added / Changed / Fixed /
Removed. The section for a version is copied into its GitHub release notes, so
write the `## [x.y.z] - YYYY-MM-DD` heading before tagging `vx.y.z`.

## [Unreleased]

### Added

- dash screen `claude`: how much of the Claude 5-hour and weekly limits is used,
  and the time until they reset.
- `fw16led claude-statusline`: a Claude Code status line command that saves the
  limits, as a fallback for the `claude` screen.

### Changed

- `claude` is last in the default dash rotation. dash therefore starts Claude
  Code (`claude -p "/usage"`) every 5 minutes, which contacts Anthropic; leave
  `claude` out of `--screens` to turn that off.

### Fixed

- `rain` and `christmas` now run at their declared default brightness of 255
  instead of 120, so they are brighter than before. Pass `--brightness 120` for
  the old level.

## [0.1.0] - 2026-12-25

First release.

### Added

- `fw16led` CLI that drives every detected Framework 16 LED Matrix module as
  one canvas, with shared `--fps`, `--brightness`, `--swap` and `--port` options.
- Effects: `rain` (Matrix digital rain), `christmas` (tree, snow and
  countdown), `life` (Game of Life with preset patterns) and `dash` (rotating
  clock and CPU / RAM / temperature / GPU / fan / network / battery screens,
  with temperature and battery alerts).
- `fw16led off` to blank the modules.
- `fw16led --version`.
- Release builds: a standalone Linux x86_64 binary, a wheel and an sdist,
  with `SHA256SUMS` and build provenance attestations.
- Nightly builds: every push to `main` updates the rolling `nightly`
  pre-release.
- Released under the MIT License.

[Unreleased]: https://github.com/kejhy93/fw16-led/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/kejhy93/fw16-led/releases/tag/v0.1.0
