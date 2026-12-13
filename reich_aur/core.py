#!/usr/bin/env python3
"""reich-aur — a small paru-like AUR helper with a local package database.

Commands:
  update                 download the AUR metadata dump and rebuild the DB
  search TERM            search the local DB (falls back to AUR RPC)
  info PKG...            show package metadata
  get PKG...             fetch PKGBUILDs (snapshot tarballs)
  install PKG...         build and install from the AUR (with deps)
  check                  list installed foreign packages with AUR updates
  upgrade                install all of the above
  stats                  database summary

Paru-style aliases: -Ss, -Si, -S, -G, -Qua, -Sua.
"""
import gzip
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request

VERSION = "0.1.0"
META_URL = "https://aur.archlinux.org/packages-meta-ext-v1.json.gz"
SNAP_URL = "https://aur.archlinux.org/cgit/aur.git/snapshot/{base}.tar.gz"
RPC_INFO = "https://aur.archlinux.org/rpc/v5/info?arg[]={}"
RPC_SEARCH = "https://aur.archlinux.org/rpc/v5/search/{term}?by=name-desc"
UA = "reich-aur/%s (+https://github.com/CodyEdwin/ReichArch)" % VERSION

HOME = os.path.expanduser("~")
STATE = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.join(HOME, ".local/share")), "reich-aur")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.join(HOME, ".cache")), "reich-aur")
DB_PATH = os.path.join(STATE, "aur.db")
PKGBUILDS = os.path.join(CACHE, "pkgbuilds")


def eprint(*a, **kw):
    print(*a, file=sys.stderr, **kw)


class C:
    """ANSI colours, paru/pacman-ish. Disabled when output is not a TTY."""
    on = sys.stdout.isatty() and not os.environ.get("NO_COLOR")

    @classmethod
    def _w(cls, code, s):
        return "\033[%sm%s\033[0m" % (code, s) if cls.on else str(s)

    @classmethod
    def bold(cls, s): return cls._w("1", s)
    @classmethod
    def dim(cls, s): return cls._w("2", s)
    @classmethod
    def red(cls, s): return cls._w("31;1", s)
    @classmethod
    def green(cls, s): return cls._w("32", s)
    @classmethod
    def yellow(cls, s): return cls._w("33", s)
    @classmethod
    def blue(cls, s): return cls._w("34;1", s)
    @classmethod
    def magenta(cls, s): return cls._w("35;1", s)
    @classmethod
    def cyan(cls, s): return cls._w("36", s)


def http_get(url, dest=None, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if dest:
            with open(dest, "wb") as f:
                shutil.copyfileobj(r, f)
            return dest
        return r.read()


def http_json(url):
    return json.loads(http_get(url).decode())


def rpc_info(names):
    out = []
    for i in range(0, len(names), 40):
        chunk = names[i:i + 40]
        q = "&".join("arg[]=" + urllib.parse.quote(n) for n in chunk)
        try:
            data = http_json("https://aur.archlinux.org/rpc/v5/info?" + q)
            out.extend(data.get("results", []))
        except Exception as exc:
            eprint("rpc info failed:", exc)
    return out


def db_connect(create=False):
    if create:
        os.makedirs(STATE, exist_ok=True)
    if not os.path.exists(DB_PATH):
        if not create:
            return None
        conn = sqlite3.connect(DB_PATH)
        conn.execute("""CREATE TABLE packages(
            name TEXT PRIMARY KEY, packagebase TEXT, version TEXT, description TEXT,
            maintainer TEXT, url TEXT, votes INTEGER, popularity REAL, outofdate INTEGER,
            firstsubmitted INTEGER, lastmodified INTEGER, license TEXT, keywords TEXT,
            depends TEXT, makedepends TEXT, checkdepends TEXT, optdepends TEXT,
            provides TEXT, conflicts TEXT, replaces TEXT, groups TEXT)""")
        conn.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
        conn.commit()
        return conn
    return sqlite3.connect(DB_PATH)


LIST_FIELDS = {"license", "keywords", "depends", "makedepends", "checkdepends",
               "optdepends", "provides", "conflicts", "replaces", "groups"}


def db_row_to_dict(row, cols):
    d = dict(zip(cols, row))
    for k in LIST_FIELDS:
        if isinstance(d.get(k), str):
            try:
                d[k] = json.loads(d[k])
            except Exception:
                d[k] = []
    return d


COLS = ["name", "packagebase", "version", "description", "maintainer", "url",
        "votes", "popularity", "outofdate", "firstsubmitted", "lastmodified",
        "license", "keywords", "depends", "makedepends", "checkdepends",
        "optdepends", "provides", "conflicts", "replaces", "groups"]


def j(v):
    return json.dumps(v or [], ensure_ascii=False)


def cmd_update(args):
    os.makedirs(CACHE, exist_ok=True)
    tmp = os.path.join(CACHE, "packages-meta-ext-v1.json.gz.part")
    eprint("downloading AUR metadata …")
    http_get(META_URL, tmp, timeout=180)
    size = os.path.getsize(tmp)
    eprint("downloaded %.1f MB, importing …" % (size / 1048576.0))

    try:
        import ijson
    except ImportError:
        eprint("python-ijson is required: sudo pacman -S python-ijson")
        return 1

    conn = db_connect(create=True)
    conn.execute("DELETE FROM packages")
    batch = []
    n = 0
    with gzip.open(tmp, "rb") as f:
        for p in ijson.items(f, "item"):
            batch.append((
                p.get("Name"), p.get("PackageBase"), p.get("Version"),
                p.get("Description"), p.get("Maintainer"), p.get("URL"),
                p.get("NumVotes") or 0, float(p.get("Popularity") or 0.0),
                1 if p.get("OutOfDate") else 0,
                p.get("FirstSubmitted") or 0, p.get("LastModified") or 0,
                j(p.get("License")), j(p.get("Keywords")), j(p.get("Depends")),
                j(p.get("MakeDepends")), j(p.get("CheckDepends")),
                j(p.get("OptDepends")), j(p.get("Provides")), j(p.get("Conflicts")),
                j(p.get("Replaces")), j(p.get("Groups")),
            ))
            if len(batch) >= 2000:
                conn.executemany("INSERT OR REPLACE INTO packages VALUES (%s)" % ",".join("?" * len(COLS)), batch)
                conn.commit()
                n += len(batch)
                batch = []
                eprint("  %d packages" % n, end="\r")
    if batch:
        conn.executemany("INSERT OR REPLACE INTO packages VALUES (%s)" % ",".join("?" * len(COLS)), batch)
        n += len(batch)
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('updated', ?)", (str(int(time.time())),))
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('count', ?)", (str(n),))
    conn.commit()
    conn.close()
    os.replace(tmp, os.path.join(CACHE, "packages-meta-ext-v1.json.gz"))
    eprint("\nimported %d packages into %s" % (n, DB_PATH))
    return 0


def db_lookup(names):
    conn = db_connect()
    if not conn:
        return {}
    out = {}
    for name in names:
        row = conn.execute("SELECT %s FROM packages WHERE name = ?" % ",".join(COLS), (name,)).fetchone()
        if row:
            out[name] = db_row_to_dict(row, COLS)
    conn.close()
    return out


def rpc_lookup(names):
    out = {}
    for r in rpc_info(names):
        p = {
            "name": r.get("Name"), "packagebase": r.get("PackageBase"),
            "version": r.get("Version"), "description": r.get("Description"),
            "maintainer": r.get("Maintainer"), "url": r.get("URL"),
            "votes": r.get("NumVotes") or 0, "popularity": r.get("Popularity") or 0.0,
            "outofdate": 1 if r.get("OutOfDate") else 0,
            "depends": r.get("Depends") or [], "makedepends": r.get("MakeDepends") or [],
            "checkdepends": r.get("CheckDepends") or [], "provides": r.get("Provides") or [],
            "optdepends": r.get("OptDepends") or [], "license": r.get("License") or [],
            "keywords": r.get("Keywords") or [], "conflicts": r.get("Conflicts") or [],
            "replaces": r.get("Replaces") or [], "groups": r.get("Groups") or [],
        }
        out[p["name"]] = p
    return out


def lookup(names):
    found = db_lookup(names)
    missing = [n for n in names if n not in found]
    if missing:
        found.update(rpc_lookup(missing))
    return found


def human(n):
    return "{:,}".format(n)


def cmd_search(args):
    if not args:
        eprint("usage: reich-aur search TERM")
        return 1
    term = " ".join(args)
    conn = db_connect()
    rows = []
    if conn:
        like = "%" + term + "%"
        rows = conn.execute(
            "SELECT name, version, description, votes, popularity, outofdate FROM packages "
            "WHERE name LIKE ? OR description LIKE ? ORDER BY (name = ?) DESC, popularity DESC, votes DESC LIMIT 40",
            (like, like, term)).fetchall()
        conn.close()
    if not rows:
        eprint("(no local DB match; querying AUR RPC)")
        try:
            data = http_json(RPC_SEARCH.format(term=urllib.parse.quote(term)))
        except Exception as exc:
            eprint("search failed:", exc)
            return 1
        for r in data.get("results", [])[:40]:
            rows.append((r.get("Name"), r.get("Version"), r.get("Description"),
                         r.get("NumVotes") or 0, r.get("Popularity") or 0.0,
                         1 if r.get("OutOfDate") else 0))
    for name, ver, desc, votes, pop, ood in rows:
        flag = C.red(" [out-of-date]") if ood else ""
        line = "%s%s %s %s%s" % (
            C.magenta("aur/"), C.bold(name), C.green(ver),
            C.dim("(%s, %.2f)" % (human(votes), pop or 0)), flag)
        print(line)
        if desc:
            print("    " + desc.strip())
    return 0


def cmd_info(args):
    if not args:
        eprint("usage: reich-aur info PKG...")
        return 1
    data = lookup(args)
    for name in args:
        p = data.get(name)
        if not p:
            print("error: package not found: %s" % name)
            continue
        def kv(label, value):
            print("%s: %s" % (C.cyan("%-15s" % label), value))

        kv("Name", C.bold(p["name"]))
        kv("PackageBase", p["packagebase"] or p["name"])
        ver = C.green(p["version"])
        if p["outofdate"]:
            ver += C.red("  [out-of-date]")
        kv("Version", ver)
        kv("Description", p["description"] or "")
        kv("Maintainer", p["maintainer"] or "(orphan)")
        kv("Votes", "%s   %s %.2f" % (human(p["votes"]), C.cyan("Popularity:"), p["popularity"]))
        if p["url"]:
            kv("URL", p["url"])
        for label, key in (("Depends", "depends"), ("Make deps", "makedepends"),
                           ("Check deps", "checkdepends"), ("Provides", "provides"),
                           ("Conflicts", "conflicts"), ("License", "license")):
            val = p.get(key)
            if val:
                kv(label, "  ".join(val))
        print()
    return 0


def pkgbase_for(name):
    p = lookup([name]).get(name)
    if not p:
        return None
    return p.get("packagebase") or name


def fetch_pkgbuild(base, quiet=False):
    os.makedirs(PKGBUILDS, exist_ok=True)
    dest = os.path.join(PKGBUILDS, base)
    if os.path.isdir(dest):
        shutil.rmtree(dest, ignore_errors=True)
    tar_path = os.path.join(PKGBUILDS, base + ".tar.gz")
    if not quiet:
        eprint("fetching %s …" % base)
    http_get(SNAP_URL.format(base=urllib.parse.quote(base)), tar_path, timeout=120)
    with tarfile.open(tar_path, "r:gz") as tf:
        try:
            tf.extractall(PKGBUILDS, filter="data")
        except TypeError:
            tf.extractall(PKGBUILDS)
    os.unlink(tar_path)
    if not os.path.isdir(dest):
        raise RuntimeError("snapshot did not contain %s/" % base)
    return dest


def parse_srcinfo(path):
    info = {"depends": [], "makedepends": [], "checkdepends": [], "provides": [], "arch": []}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if " = " not in line:
                continue
            k, v = line.rstrip("\n").split(" = ", 1)
            k = k.strip()
            if k in ("depends", "makedepends", "checkdepends", "provides", "arch"):
                info[k].append(v)
            elif k == "pkgbase":
                info["pkgbase"] = v
            elif k == "pkgver":
                info["pkgver"] = v
    return info


def dep_name(dep):
    return re.split(r"[<>=]", dep, maxsplit=1)[0].strip()


def pacman_unmet(dep):
    r = subprocess.run(["pacman", "-T", dep], capture_output=True, text=True)
    return r.returncode != 0


def pacman_installed(name):
    return subprocess.run(["pacman", "-Q", name], capture_output=True).returncode == 0


def run_sudo(args):
    return subprocess.run(["sudo"] + args)


def fakeroot_works():
    try:
        return subprocess.run(["fakeroot", "/bin/true"], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


def ensure_fakeroot():
    """Arch's fakeroot is SYSV-only and this kernel has no SYSV IPC. Build the
    upstream TCP variant once (as in WSL) so makepkg can run unprivileged."""
    if fakeroot_works():
        return True
    eprint("building fakeroot-tcp (one-time; Android has no SysV IPC) …")
    ver = "1.37.1.1"
    url = ("https://deb.debian.org/debian/pool/main/f/fakeroot/"
           "fakeroot_%s.orig.tar.gz" % ver)
    tar = os.path.join(CACHE, "fakeroot-%s.tar.gz" % ver)
    src = os.path.join(CACHE, "fakeroot-src")
    try:
        os.makedirs(CACHE, exist_ok=True)
        if not os.path.exists(tar):
            http_get(url, tar, timeout=180)
        shutil.rmtree(src, ignore_errors=True)
        os.makedirs(src)
        subprocess.run(["tar", "-xzf", tar, "-C", src, "--strip-components=1"], check=True)
        boot = "./bootstrap.sh" if os.path.exists(os.path.join(src, "bootstrap.sh")) else "./bootstrap"
        steps = [
            [boot],
            ["./configure", "--prefix=/usr/local",
             "--libdir=/usr/local/lib/fakeroot", "--disable-static",
             "--disable-nls", "--with-ipc=tcp"],
            ["make", "-j%d" % (os.cpu_count() or 2)],
            ["sudo", "make", "install"],
        ]
        for cmd in steps:
            r = subprocess.run(cmd, cwd=src)
            if r.returncode != 0:
                eprint("fakeroot-tcp build failed at: %s" % " ".join(cmd))
                return False
        return fakeroot_works()
    except Exception as exc:
        eprint("fakeroot-tcp build failed: %s" % exc)
        return False


def patched_makepkg():
    """makepkg refuses root and always wraps packaging in fakeroot. Android has
    no SysV IPC, so fakeroot cannot start. Patch a private copy to (a) allow
    root, (b) skip the fakeroot re-exec, (c) not require FAKEROOTKEY. The
    packaging pass then runs directly as root and produces root-owned files."""
    src = "/usr/bin/makepkg"
    outdir = os.path.join(CACHE, "bin")
    out = os.path.join(outdir, "makepkg")
    os.makedirs(outdir, exist_ok=True)
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src):
        return out
    text = open(src, encoding="utf-8").read()
    text = re.sub(r"if \(\( EUID == 0 \)\); then", "if false; then", text, count=1)
    text = text.replace(
        'fakeroot -- bash -$- "${BASH_SOURCE[0]}" -F "${ARGLIST[@]}"',
        'bash -$- "${BASH_SOURCE[0]}" -F "${ARGLIST[@]}"', 1)
    text = re.sub(r"if \[\[ -z \$FAKEROOTKEY \]\]; then", "if false; then", text, count=1)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(out, 0o755)
    return out


def ensure_base_devel():
    # fakeroot cannot work on Android (no SysV IPC); we build as root instead.
    if shutil.which("makepkg"):
        return True
    eprint("installing base-devel (build tools) …")
    return run_sudo(["pacman", "-S", "--needed", "--noconfirm", "base-devel"]).returncode == 0


def aur_provider(dep):
    """Find an AUR package that satisfies dep (by name or provides)."""
    conn = db_connect()
    if not conn:
        return None
    row = conn.execute("SELECT name FROM packages WHERE name = ?", (dep,)).fetchone()
    if not row:
        row = conn.execute(
            "SELECT name FROM packages WHERE provides LIKE ? ORDER BY popularity DESC LIMIT 1",
            ('%"' + dep + '"%',)).fetchone()
    conn.close()
    return row[0] if row else None


def resolve(plan, seen, wanted, force=False):
    for dep in wanted:
        name = dep_name(dep)
        if not name or name in seen:
            continue
        seen.add(name)
        if not force and not pacman_unmet(name):
            continue
        aur = aur_provider(name)
        if not aur:
            r = run_sudo(["pacman", "-S", "--needed", "--noconfirm", name])
            if r.returncode != 0:
                raise RuntimeError("cannot satisfy dependency: %s" % name)
            continue
        base = pkgbase_for(aur) or aur
        if base in [b for b, _ in plan]:
            continue
        src = fetch_pkgbuild(base)
        info = parse_srcinfo(os.path.join(src, ".SRCINFO"))
        deps = info["depends"] + info["makedepends"] + info["checkdepends"]
        resolve(plan, seen, deps)
        plan.append((base, info))


def build_and_install(base, info):
    src = os.path.join(PKGBUILDS, base)
    if not os.path.isdir(src):
        src = fetch_pkgbuild(base)
    arch = info.get("arch") or []
    if arch and "any" not in arch and "aarch64" not in arch:
        eprint("warning: %s declares arch=%s; building anyway (may fail)" % (base, " ".join(arch)))
    makepkg = shutil.which("makepkg") or "/usr/bin/makepkg"
    eprint("building %s …" % base)
    path = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    if ensure_fakeroot():
        env = dict(os.environ)
        env["PATH"] = path
        r = subprocess.run([makepkg, "-df", "--noconfirm"], cwd=src, env=env)
        if r.returncode != 0:
            raise RuntimeError("build failed: %s" % base)
    else:
        eprint("note: fakeroot-tcp unavailable; packaging as root")
        mk = patched_makepkg()
        r = subprocess.run(["sudo", "env", "PATH=" + path, mk, "-df", "--noconfirm"], cwd=src)
        if r.returncode != 0:
            raise RuntimeError("build failed: %s" % base)
        # The build ran as root; hand the tree back so later runs can clean it.
        subprocess.run(["sudo", "chown", "-R", "%d:%d" % (os.getuid(), os.getgid()), src])
    files = sorted(
        [os.path.join(src, f) for f in os.listdir(src)
         if re.search(r"\.pkg\.tar\.(xz|zst|gz)$", f)],
        key=os.path.getmtime)
    if not files:
        raise RuntimeError("no package produced for %s" % base)
    eprint("installing %s …" % ", ".join(os.path.basename(f) for f in files))
    if run_sudo(["pacman", "-U", "--noconfirm"] + files).returncode != 0:
        raise RuntimeError("install failed: %s" % base)


def cmd_install(args):
    if not args:
        eprint("usage: reich-aur install PKG...")
        return 1
    if os.geteuid() == 0:
        eprint("error: run reich-aur as your user (makepkg refuses root); it uses sudo only to install")
        return 1
    if not ensure_base_devel():
        eprint("error: base-devel is required")
        return 1
    names = [a for a in args if not a.startswith("-")]
    missing = [n for n in names if n not in lookup([n]) and not aur_provider(n)]
    if missing:
        eprint("error: not in AUR: %s" % " ".join(missing))
        return 1
    plan, seen = [], set()
    for n in names:
        # Explicit targets are always rebuilt, even if the same version is
        # already installed (paru-style -S); their deps are still skipped when
        # satisfied.
        resolve(plan, seen, [n], force=True)
    if not plan:
        eprint("nothing to do")
        return 0
    eprint("build order: " + " -> ".join(b for b, _ in plan))
    for base, info in plan:
        build_and_install(base, info)
    return 0


def vercmp(a, b):
    try:
        r = subprocess.run(["vercmp", a, b], capture_output=True, text=True)
        return int(r.stdout.strip() or 0)
    except (FileNotFoundError, ValueError):
        # Portable fallback (no pacman/vercmp on this host).
        def key(v):
            return [int(x) if x.isdigit() else x
                    for x in re.split(r"[.:\-]", v)]
        ka, kb = key(a), key(b)
        return (ka > kb) - (ka < kb)


def foreign_packages():
    r = subprocess.run(["pacman", "-Qm"], capture_output=True, text=True)
    out = []
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2:
            out.append((parts[0], parts[1]))
    return out


def cmd_check(args):
    foreign = foreign_packages()
    if not foreign:
        print("no foreign (AUR) packages installed")
        return 0
    data = lookup([n for n, _ in foreign])
    n = 0
    for name, ver in foreign:
        p = data.get(name)
        if not p:
            continue
        if vercmp(ver, p["version"]) < 0:
            print("%s %s -> %s" % (C.bold(name), C.dim(ver), C.green(p["version"])))
            n += 1
    if n == 0:
        print(C.green("all %d AUR packages are up to date" % len(foreign)))
    return 0


def cmd_upgrade(args):
    foreign = foreign_packages()
    data = lookup([n for n, _ in foreign])
    todo = [n for n, ver in foreign if n in data and vercmp(ver, data[n]["version"]) < 0]
    if not todo:
        print("nothing to upgrade")
        return 0
    print("upgrading: " + " ".join(todo))
    return cmd_install(todo)


def cmd_get(args):
    if not args:
        eprint("usage: reich-aur get PKG...")
        return 1
    rc = 0
    for name in args:
        base = pkgbase_for(name)
        if not base:
            eprint("not found: %s" % name)
            rc = 1
            continue
        print(fetch_pkgbuild(base, quiet=True))
    return rc


def cmd_stats(args):
    conn = db_connect()
    if not conn:
        print("no database; run: reich-aur update")
        return 1
    count = conn.execute("SELECT COUNT(*) FROM packages").fetchone()[0]
    updated = conn.execute("SELECT value FROM meta WHERE key='updated'").fetchone()
    conn.close()
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(int(updated[0]))) if updated else "never"
    print("packages: %s" % human(count))
    print("updated : %s" % when)
    print("database: %s (%s)" % (DB_PATH, "%.1f MB" % (os.path.getsize(DB_PATH) / 1048576.0)))
    return 0
