#!/usr/bin/env python3
"""Gate `real` (AT-21, plan doc 04 §7): the libraries of this machine come out the same as with GNU ar.

    real.py [--all | --most MB] [-j N] [PATH...]

For the static libraries below /usr/lib and /usr/local/lib, or each PATH, npkar and GNU ar

 - list it (t, tv) and print all that it holds (p): the same output;
 - make its index anew (s): the same bytes;
 - take it apart (x) and put it together again from the files (rc): the same files, and the same archive;
 - add a file, replace a member in the middle, and delete one: the same archives.

Then --check finds nothing wrong with what npkar made. Of one library under several names one is taken. The small ones come first, up to 200 MB
in all or as many as --most says, since some machines have thousands. --all takes every one.
"""
import argparse
import concurrent.futures
import filecmp
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import ar_audit  # noqa: E402
import model  # noqa: E402

TOOLS = {"npkar": os.path.abspath(os.environ.get("NPKAR", ROOT / "build/npkar")), "GNU ar": shutil.which("ar")}
TOPS = ["/usr/lib", "/usr/lib32", "/usr/lib64", "/usr/libx32", "/usr/local/lib"]
MACHINES_OF_GNU = {b"\x64\x86", b"\x4c\x01"}  # COFF objects that GNU ar for Linux reads


def libraries(tops):
    """The archives below some directories, each once whatever names it has, the smallest first."""
    found = {}
    for top in tops:
        for path in [top] if os.path.isfile(top) else (os.path.join(folder, name) for folder, _, names in os.walk(top) for name in names if name.endswith((".a", ".lib", ".rlib"))):
            path = os.path.realpath(path)
            if os.path.isfile(path) and os.access(path, os.R_OK):
                with open(path, "rb") as file:
                    if file.read(8) in (model.MAGIC, model.THIN):
                        found[os.stat(path).st_ino] = path
    return sorted(found.values(), key=os.path.getsize)


def run(tool, words, folder, output=None):
    """What a command prints, or a digest of that if it's much, and whether it succeeded."""
    with subprocess.Popen([TOOLS[tool], *words], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=os.environ | {"TZ": "UTC", "LC_ALL": "C"}) as child:
        digest, first = hashlib.sha256(), b""
        while piece := child.stdout.read(1 << 20):
            digest.update(piece)
            first = first or piece[:20000]
    return child.returncode == 0, digest.hexdigest(), first


def knows_all_objects(archive):
    """Whether GNU ar reads the objects of an archive: those of macOS, of WebAssembly, and of Windows for other processors it doesn't."""
    for member in archive.members:
        head = bytes(member.data[member.start:member.start + 20])[:member.length] if member.data else b""
        if head[:4] in ar_audit.MACH_O | {b"\0asm"} or head[:2] in ar_audit.COFF - MACHINES_OF_GNU - {b"\0\0"} and len(head) == 20:
            return False
    return True


def one(path):
    """What comes out otherwise for one archive, and how many comparisons there were."""
    archive = ar_audit.read(path, ar_audit.ignore)
    if archive.kind not in ("Gnu", "GnuThin") or not knows_all_objects(archive):
        return [], 0
    wrong, compared = [], 0
    names = [os.fsdecode(member.name) for member in archive.members]
    with tempfile.TemporaryDirectory(prefix="npkar-real-") as place:
        folders = {tool: pathlib.Path(place, tool.split()[0]) for tool in TOOLS}
        for folder in folders.values():
            (folder / "out").mkdir(parents=True)

        def same(what, words, inside=".", files=("x.a",)):
            nonlocal compared
            compared += 1
            gnu, mine = (run(tool, words, folders[tool] / inside) for tool in ("GNU ar", "npkar"))
            if gnu[:2] != mine[:2]:
                at = next((i for i, (a, b) in enumerate(zip(gnu[2], mine[2])) if a != b), min(len(gnu[2]), len(mine[2])))
                wrong.append(f"{path}: {what}: GNU ar {'succeeds' if gnu[0] else 'fails'} and prints {gnu[2][at:at + 80]!r} at {at}, npkar {'succeeds' if mine[0] else 'fails'} with {mine[2][at:at + 80]!r}")
            for name in files:
                a, b = (folders[tool] / name for tool in TOOLS)
                if a.exists() != b.exists() or a.exists() and not filecmp.cmp(a, b, shallow=False):
                    wrong.append(f"{path}: {what}: {name} comes out otherwise")

        for words in ("t", "tv", "p"):
            same(words, [words, path], files=())
        for folder in folders.values():
            shutil.copyfile(path, folder / "x.a")
        if archive.kind == "Gnu":
            same("s", ["s", "x.a"])
            # A file has its place once, and none that leads out of here or to a directory that isn't there
            if all(name and "/" not in name for name in names):
                same("x", ["x", path], "out", [f"out/{name}" for name in dict.fromkeys(names)])
                once = [f"./{name}" for name in dict.fromkeys(names)]
                for folder in folders.values():
                    pathlib.Path(folder, "names").write_text("".join(f'"{name}"\n' for name in once))
                same("rc of what x wrote", ["rc", "../y.a", "@../names"], "out", ["y.a"])
            for folder in folders.values():
                (folder / "a_new_file_with_a_long_name").write_bytes(b"something new")
            same("r of a new file", ["r", "x.a", "a_new_file_with_a_long_name"])
            if names:
                middle = names[len(names) // 2]
                for folder in folders.values():
                    (folder / os.path.basename(middle)).write_bytes(b"something else")
                if "/" not in middle and middle:
                    same("r of a member", ["r", "x.a", f"./{middle}"])
                    same("d of a member", ["d", "x.a", f"./{names[0]}"])
            made = [name for name in ("x.a", "y.a") if (folders["npkar"] / name).exists()]
            compared += 1
            said = subprocess.run([TOOLS["npkar"], "--check", *made], cwd=folders["npkar"], capture_output=True, text=True, errors="replace").stderr
            if said and run("npkar", ["t", path], place)[0]:  # what's damaged stays as it is
                wrong.append(f"{path}: --check of what npkar made: {said[:500]}")
    return wrong, compared


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--most", type=float, default=200)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("-j", type=int, default=min(os.cpu_count() or 2, 6))
    parser.add_argument("paths", nargs="*")
    a = parser.parse_args()
    found = libraries(a.paths or TOPS)
    chosen, total = [], 0
    for path in found:
        total += os.path.getsize(path)
        if total <= a.most * 1e6 or a.all or a.paths:
            chosen.append(path)
    chosen.reverse()  # the largest first, so that nobody waits for one at the end
    wrong, compared, other = [], 0, 0
    with concurrent.futures.ProcessPoolExecutor(a.j) as pool:
        for more, count in pool.map(one, chosen):
            wrong += more
            compared += count
            other += not count
    if wrong:
        print("\n".join(line[:700] for line in wrong[:40]))
    if compared < 20:
        wrong.append("too little was compared")
    size = sum(map(os.path.getsize, chosen)) / 1e6
    print(f"{len(chosen)} libraries of this machine, {size:.0f} MB: {compared} comparisons, and {len(wrong)} come out otherwise. "
          f"{other} have objects that GNU ar doesn't read, and {len(found) - len(chosen)} are left out")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
