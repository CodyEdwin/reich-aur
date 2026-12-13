"""Command line front end for reich-aur."""
import os
import sys

from . import core

USAGE = """reich-aur — a small paru-like AUR helper with a local package database.

Commands:
  update                 download the AUR metadata dump and rebuild the DB
  search TERM            search the local DB (falls back to AUR RPC)
  info PKG...            show package metadata
  get PKG...             fetch PKGBUILDs (snapshot tarballs)
  install PKG...         build and install from the AUR (with deps)
  check                  list installed foreign packages with AUR updates
  upgrade                install all of the above
  stats                  database summary

Paru-style aliases: -Ss, -Si, -S, -G, -Qua, -Sua."""

COMMANDS = {
    "update": core.cmd_update, "sync": core.cmd_update,
    "search": core.cmd_search, "-ss": core.cmd_search,
    "info": core.cmd_info, "-si": core.cmd_info,
    "install": core.cmd_install, "-s": core.cmd_install,
    "get": core.cmd_get, "-g": core.cmd_get,
    "check": core.cmd_check, "-qua": core.cmd_check,
    "upgrade": core.cmd_upgrade, "-sua": core.cmd_upgrade,
    "stats": core.cmd_stats,
}


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    cmd = argv[0].lower()
    fn = COMMANDS.get(cmd)
    if not fn:
        core.eprint("unknown command: %s" % argv[0])
        core.eprint("commands: update search info get install check upgrade stats")
        return 1
    try:
        return fn(argv[1:])
    except KeyboardInterrupt:
        core.eprint("\ninterrupted")
        return 130
    except Exception as exc:
        core.eprint("error: %s" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
