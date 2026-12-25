# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Each release lists breaking changes first, then Added / Changed / Fixed /
Removed. The section for a version is copied into its GitHub release notes, so
write the `## [x.y.z] - YYYY-MM-DD` heading before tagging `vx.y.z`.

## [Unreleased]

### Breaking changes

- Out-of-range option values are now an error instead of being silently
  adjusted or crashing: `--fps` 1-240, `--brightness` 0-255, `--duration`
  1-86400, `--alert-temp` 0-150, `--alert-battery` 0-100, `rain --density` and
  `--speed` 0-100, `christmas --snow` 0-100, `life --speed` 0.1-100, `life
  --density` 0-1 and `life --linger` 0-3600. Values that are not finite numbers
  and an empty `--port` are rejected too.

### Added

- A JSON settings file (`~/.config/fw16led/config.json`, or `--config FILE`)
  for the shared options and those of each effect; the command line overrides
  it.
- `fw16led config init` writes a starter settings file and `fw16led config
  path` prints its location.
- A running effect reloads the settings file when it changes: `dash` at the end
  of the current screen or after 20 seconds, the other effects with a fade.
- `--no-swap` and `--no-12h`.

- dash screen `claude`: how much of the Claude 5-hour and weekly limits is used,
  and the time until they reset.
- `fw16led claude-statusline`: a Claude Code status line command that saves the
  limits, as a fallback for the `claude` screen.

### Changed

- `claude` is last in the default dash rotation. dash therefore starts Claude
  Code (`claude -p "/usage"`) every 5 minutes, which contacts Anthropic; leave
  `claude` out of `--screens` to turn that off.
- A serial device that cannot be opened is reported in one line instead of a
  traceback.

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
