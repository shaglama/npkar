"""What the rungs of the ladder share (plan doc 04 §9, WP-33): sources that are pinned, and a PATH on which no other archiver answers."""
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import tomllib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
NPKAR = os.path.abspath(os.environ.get("NPKAR", ROOT / "build/npkar"))
LLVM_BIN = pathlib.Path(os.environ.get("LLVM_BIN", "/usr/lib/llvm-20/bin"))
SOURCES = pathlib.Path(os.environ.get("TROPHY_SOURCES", ROOT / "build/tools/sources"))
JOBS = os.environ.get("TROPHY_JOBS", str(min(os.cpu_count() or 2, 8)))
ARCHIVERS = ["ar", "ranlib", "llvm-ar", "llvm-ranlib", "gcc-ar", "gcc-ranlib", "x86_64-linux-gnu-ar", "x86_64-linux-gnu-ranlib", "x86_64-linux-gnu-gcc-ar", "x86_64-linux-gnu-gcc-ranlib"]


class Failed(Exception):
    pass


def need(ok, why):
    if not ok:
        raise Failed(why)


def pins(file="pins.toml"):
    return tomllib.loads((HERE / file).read_text())


def digest(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def digest_of_all(folder):
    """The checksum of the paths, modes and contents of all files below a folder."""
    whole = hashlib.sha256()
    for path in sorted(folder.rglob("*"), key=lambda path: str(path).encode()):
        if path.is_symlink():
            whole.update(f"link {path.relative_to(folder)}\0{os.readlink(path)}\0".encode())
        elif path.is_file():
            whole.update(f"{'run' if path.stat().st_mode & 0o100 else 'file'} {path.relative_to(folder)}\0{digest(path)}\0".encode())
    return whole.hexdigest()


def source(name, pin):
    """The folder with a project's files as they're pinned. They're fetched once. Nobody writes to it."""
    place = SOURCES / f"{name}-{(pin.get('commit') or pin['sha256'])[:12]}"
    if place.exists():
        return place
    SOURCES.mkdir(parents=True, exist_ok=True)
    new = SOURCES / f".{name}-{os.getpid()}"
    new.mkdir()
    try:
        if "commit" in pin:
            git = lambda *words: subprocess.run(["git", "-C", str(new), *words], check=True, capture_output=True)
            git("init", "-q")
            git("fetch", "-q", "--depth", "1", pin["repo"], pin["commit"])
            git("checkout", "-q", "FETCH_HEAD")
            shutil.rmtree(new / ".git")
        else:
            packed = new / "packed"
            subprocess.run(["curl", "-fsSL", "--retry", "3", "--connect-timeout", "20", "-o", str(packed), pin["url"]], check=True)
            need(digest(packed) == pin["sha256"], f"{pin['url']} has the checksum {digest(packed)}, and not the pinned one")
            with tarfile.open(packed) as tar:
                tar.extractall(new, filter="data")
            packed.unlink()
            (top,) = new.iterdir()
            for path in list(top.iterdir()):
                path.rename(new / path.name)
            top.rmdir()
        if "files" in pin:
            need(digest_of_all(new) == pin["files"], f"{name}: the files have the checksum {digest_of_all(new)}, and not the pinned one")
        try:
            new.rename(place)
        except OSError:  # another rung has fetched the same files meanwhile
            if not place.is_dir():
                raise
    except subprocess.CalledProcessError as why:
        raise Failed(f"{name} can't be fetched: {(why.stderr or b'').decode(errors='replace')[-300:]}") from None
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return place


class Desk:
    """A directory for one rung, with npkar installed in it by its two names, and a PATH whose other archivers fail and leave a note."""

    def __init__(self, folder):
        self.folder = pathlib.Path(folder)
        self.note = self.folder / "called"
        for name in ("npkar", "forbidden"):
            (self.folder / name).mkdir()
        for name in ("ar", "ranlib"):
            (self.folder / "npkar" / name).symlink_to(NPKAR)
        for name in ARCHIVERS:
            path = self.folder / "forbidden" / name
            # To ask for a version, as some configure scripts do for their log, is no work
            path.write_text(f'#!/bin/sh\n[ "$*" = --version ] || echo "{name} $*" >> "{self.note}"\necho "{name}: nobody may call this here" >&2\nexit 99\n')
            path.chmod(0o755)

    def environment(self, ar=None, ranlib=None, **more):
        """With npkar as AR and RANLIB and nothing else, or with the two programs that are named, and then without the guard."""
        guarded = ar is None
        path = f"{self.folder / 'forbidden'}:{os.environ['PATH']}" if guarded else os.environ["PATH"]
        chosen = {"AR": ar or str(self.folder / "npkar/ar"), "RANLIB": ranlib or str(self.folder / "npkar/ranlib")}
        return {**{k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "CFLAGS", "LDFLAGS", "CC")}, "PATH": path, "LC_ALL": "C.UTF-8", "JOBS": JOBS, **chosen, **more}

    def nobody_else(self):
        """Fails if a program has called another archiver."""
        need(not self.note.exists(), f"other archivers were called: {self.note.read_text()[:500] if self.note.exists() else ''}")


def shell(command, folder, environment, seconds=900):
    ran = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", command], cwd=folder, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=seconds)
    need(ran.returncode == 0, f"$ {command}\n  exits {ran.returncode} and says, at its end:\n{ran.stdout[-2500:]}")
    return ran.stdout


def rung(climb):
    """Runs a rung's function, and ends the program with 0 or 1."""
    try:
        print(climb())
    except Failed as why:
        sys.exit(f"{climb.__module__ if climb.__module__ != '__main__' else pathlib.Path(sys.argv[0]).stem}: {why}")
