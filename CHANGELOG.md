# Changelog — reich-aur

## 0.1.0 — 2026-12-13

- Extracted from ReichArch's single-file helper into a package (`core` + `cli`).
- Local AUR database from the metadata dump (~130k packages) via ijson.
- `update`, `search`, `info`, `get`, `install`, `check`, `upgrade`, `stats`.
- Colored, paru-style output; RPC fallback when the DB is missing.
- Dependency resolution, makepkg builds, pacman install.
- fakeroot-tcp bootstrap for systems without SysV IPC; root fallback.
