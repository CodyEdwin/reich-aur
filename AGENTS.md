# AGENTS — reich-aur

## Overview

`reich-aur` is a paru-like AUR helper with a local metadata DB. It is vendored
into [ReichArch](https://github.com/CodyEdwin/ReichArch) and invoked as
`reich aur`.

## Rules

- **No ReichArch imports.** This repo must work on any Arch-like system with
  Python; OS integration stays in ReichArch.
- Keep `core.py` free of CLI concerns; `cli.py` owns argument dispatch.
- New commands: add `cmd_*` to `core.py`, register in `cli.py`, document in
  README + CHANGELOG.
- Colour helpers disable themselves when stdout is not a TTY (`NO_COLOR` too).
- Test before release: `sh tests/smoke.sh`, plus a manual `search`/`stats`.

## Structure

- `core.py` — DB schema/import, RPC, lookups, .SRCINFO, dependency resolution,
  fakeroot-tcp bootstrap, makepkg build/install, upgrade checks.
- `cli.py` — command table (`COMMANDS`) and `main`.
- `bin/reich-aur` — launcher.
- `tests/` — smoke test.

## History

- 0.1.0 — extracted from the ReichArch monolith; DB import, search/info/get/
  install/check/upgrade, colored output, fakeroot-tcp support.

## Roadmap

- Split `core.py` into `db.py`, `rpc.py`, `srcinfo.py`, `resolve.py`, `build.py`.
- ARM compatibility annotations (which AUR recipes build on aarch64).
- Split-package/version edge cases; PKGBUILD review before build.
- Optional weekly DB refresh helper (ReichArch already runs it via cron).

## Release

Bump `VERSION` in `core.py`, update `CHANGELOG.md`, tag `vX.Y.Z`, and sync
`ReichArch/app/src/main/assets/bootstrap/reich-aur`.

## Language policy

- **JVM/Android code: Java only. Never Kotlin.**
