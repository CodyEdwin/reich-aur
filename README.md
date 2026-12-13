# reich-aur

A small paru-like AUR helper for [ReichArch](https://github.com/CodyEdwin/ReichArch).

- local SQLite database of the AUR metadata dump (~130k packages)
- offline `search` / `info`, RPC fallback
- `get` PKGBUILDs, `install` with dependency resolution
- `check` / `upgrade` for foreign packages
- colored, paru-style output
- unprivileged builds via fakeroot-tcp (built automatically on first use on
  systems without SysV IPC, such as Android)

## Install

```sh
git clone https://github.com/CodyEdwin/reich-aur
cd reich-aur
sudo ./install.sh
```

Arch: `makepkg -si`.

Dependencies: `python`; `python-ijson` for `update`; `base-devel` for builds.

## Usage

```
reich-aur update            # refresh the local database
reich-aur search firefox    # colored results
reich-aur info pfetch
reich-aur get pfetch        # fetch PKGBUILD/.SRCINFO
reich-aur install pfetch    # resolve deps, build, install
reich-aur check             # list AUR updates
reich-aur upgrade
reich-aur stats
```

Aliases: `-Ss`, `-Si`, `-S`, `-G`, `-Qua`, `-Sua`.

## Architecture

```
bin/reich-aur        launcher
reich_aur/core.py    database, RPC, .SRCINFO, dependency resolution, builds
reich_aur/cli.py     command table and argument dispatch
tests/               smoke test
```

`core.py` is deliberately dependency-light; UI/prompt integration lives in
ReichArch, not here. The DB is `~/.local/share/reich-aur/aur.db`.

## Notes

- Android's kernel has no SysV IPC, so Arch's fakeroot cannot run. On first
  build, reich-aur compiles upstream fakeroot with `--with-ipc=tcp` into
  `/usr/local` and verifies it; a patched-makepkg root fallback exists.
- Many x86_64-only AUR recipes will not build on aarch64.

## License

MIT.
