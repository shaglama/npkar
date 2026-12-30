#!/usr/bin/env python3
"""Gate `units` (AT-06, plan doc 05 §4): the parts of npkar that can be called alone.

    run.py [--self-test [WORD...]]

Builds each driver of this directory at -O0 and at -O2, gives it jobs, and compares what it says with
what Python works out. The random jobs are the same in every run.

With --self-test it then plants faults in a copy of the source, and has to find each. With words, it does only
that, and only for files that have one in their name.
"""
import functools
import os
import pathlib
import random
import struct
import subprocess
import sys
import tempfile
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
import model  # noqa: E402
import objects  # noqa: E402
from model import MAGIC, THIN, Member, header  # noqa: E402

LEVELS = ("-O0", "-O2")
SRC_CHANGED, SRC_TOO_SHORT, ELOOP = -1, -2, 40


FEW = 12  # a program opens no more files than this at once, whatever it's asked


def ask(program, jobs, folder):
    """What the driver says to each job. A job is a tuple of words."""
    program = ["prlimit", f"--nofile={FEW}", program]
    out = []
    for i in range(0, len(jobs), 400):
        words = [os.fsencode(str(w)) for job in jobs[i:i + 400] for w in job]
        r = subprocess.run([*program, *words], cwd=folder, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
        if r.returncode:
            return [f"exit {r.returncode}"] * len(jobs)
        out += [os.fsdecode(line) for line in r.stdout.split(b"\n")[:-1]]
    return out


def compare(what, program, folder, table):
    """Runs a table of (job, answer) and gives the lines about those that differ."""
    said = ask(program, [job for job, _ in table], folder)
    wrong = [f"{what}: {' '.join(map(str, job))!r} gives {got!r}, and should give {want!r}" for (job, want), got in zip(table, said) if got != want]
    if len(said) != len(table):
        wrong.append(f"{what}: {len(said)} lines for {len(table)} jobs")
    return wrong[:6]


# --- src/io -----------------------------------------------------------------------------------


def make_tree(folder, dice):
    """Directories, files and links with odd ways, and paths through them."""
    places = [""]
    for i in range(12):
        place = os.path.join(dice.choice(places), dice.choice(["a", "b", "deep er", "ü", "x.y"]) + str(i))
        (folder / place).mkdir()
        places.append(place)
    files = []
    for i in range(12):
        files.append(os.path.join(dice.choice(places), f"f{i}"))
        (folder / files[-1]).write_text(str(i))
    links = []
    for i in range(14):
        at = os.path.join(dice.choice(places), f"l{i}")
        to = dice.choice(places[1:] + files + links + ["nowhere/at/all"])
        whole = folder / to
        os.symlink(whole if dice.random() < 0.4 else os.path.relpath(whole, os.path.realpath((folder / at).parent)), folder / at)
        links.append(at)
    (folder / "chain0").write_text("the end")
    for i in range(41):  # the kernel follows 40, and so does npkar
        os.symlink(f"chain{i}", folder / f"chain{i + 1}")
    os.symlink("round2", folder / "round1")
    os.symlink("round1", folder / "round2")
    return places, files, links


def paths(folder, dice):
    places, files, links = make_tree(folder, dice)
    here = os.path.realpath(folder)

    def some():
        parts = [dice.choice(places + files + links + ["missing", "missing/too"])]
        for _ in range(dice.randrange(4)):
            parts.append(dice.choice(["..", ".", "", "a0", dice.choice(places) or ".", dice.choice(links)]))
        path = "/".join(parts) or "."
        return here + "/" + path if dice.random() < 0.3 else path

    def real(path):
        return os.path.realpath(os.path.join(here, path))

    table = []
    for _ in range(600):
        a, b = some(), some()
        table.append((("real", a), real(a)))
        table.append((("way", a, b), os.path.relpath(real(b), real(a))))
    for path in ("/", "//", "/..", "/../..", ".", "..", "", "/tmp/", "/nowhere/../x"):
        table.append((("real", path), real(path) if path != "//" else "/"))
    table += [(("real", "chain40"), here + "/chain0"), (("real", "chain41"), f"error {ELOOP}")]
    table += [(("real", "round1"), f"error {ELOOP}"), (("real", "round1/x"), f"error {ELOOP}")]
    for a, b in (("/", "/a/b"), ("/a/b", "/"), ("/a", "/a"), ("/ab", "/a"), ("/a", "/ab")):
        table.append((("way", a, b), os.path.relpath(b, a)))
    for path, directory in (("a", "."), ("a/b", "a"), ("a//b", "a"), ("/a", "/"), ("//a", "/"), ("a/b/", "a/b"), ("../a", ".."), ("/a/b/c", "/a/b")):
        table.append((("dir", path), directory))
    for path in ("a", "a/b", "/a", "a/", "a/b c", "/", "x" * 300 + "/" + "y" * 300):
        table.append((("last", path), path.rsplit("/", 1)[-1]))
    for directory, name, want in ((".", "a", "./a"), ("", "a", "a"), ("d", "a", "d/a"), ("d/", "a", "d/a"), ("/", "a", "/a"), ("../d", "a/b", "../d/a/b")):
        table.append((("in", directory, name), want))
    for other, name, want in (("x.a", "a", "a"), ("./x.a", "a", "./a"), ("d/x.a", "a", "d/a"), ("d//x.a", "e/a", "d//e/a"), ("/x.a", "a", "/a"), ("d/x.a", "/a", "/a"), ("d/", "a", "d/a")):
        table.append((("beside", other, name), want))
    return table


def numbers(dice):
    table = []
    edges = ["00" * 8, "ff" * 8, "80" + "00" * 7, "00" * 7 + "80", "7f" + "ff" * 7, "0102030405060708"]
    for text in edges + [dice.randbytes(8).hex() for _ in range(200)]:
        for size in (1, 2, 4, 8):
            values = [int.from_bytes(bytes.fromhex(text)[:size], order, signed=size == 8) for order in ("little", "big")]
            table.append((("number", text, size), f"{values[0]} {values[1]}"))
    for n in [0, 9, 10, 99, 100, 2 ** 31, 2 ** 32, 2 ** 63 - 1, -1, -9, -10, -(2 ** 63)] + [dice.randrange(-10 ** 12, 10 ** 12) for _ in range(60)]:
        width = dice.randrange(16)
        table.append((("write", n, width), f"{n:{width}}" + (f"|{n:x}|{n:o}" if n >= 0 else "")))
    for number in (1, 2, 5, 6, 9, 11, 12, 13, 16, 17, 18, 19, 20, 21, 22, 23, 24, 26, 27, 28, 29, 30, 31, 32, 36, 40, 116, 122):
        table.append((("words", number), os.strerror(number)))
    return table + [(("words", 999), "error 999 of the system")]


def loading(folder, dice):
    data = dice.randbytes(200_001)
    (folder / "data").write_bytes(data)
    (folder / "empty").touch()
    with open(folder / "huge", "wb") as f:  # 5 GB, with nothing in it but its last bytes
        f.seek(5_000_000_000 - 4)
        f.write(b"last")
    (folder / "locked").write_text("x")
    (folder / "locked").chmod(0)
    os.utime(folder / "data", ns=(5, 1_234_567_890_123_456_789))
    spans = [(0, 0), (0, 1), (200_000, 1), (0, 200_001), (100, 65_536), (65_535, 2), (199_990, 11), (3, 4), (66_000, 5), (65_990, 20), (66_000, 65_000), (5, 5)]
    table = [(("load", "data", at, n), data[at:at + n].hex()) for at, n in spans]
    for at, n in ((200_001, 1), (0, 200_002), (-1, 1), (5, -1), (2 ** 62, 2 ** 62), (200_000, 2)):
        table.append((("load", "data", at, n), f"error {SRC_TOO_SHORT}"))
    # Two parts of one file: the second one may be in memory already, in part, or not at all.
    pairs = [((0, 1), (65_530, 10)), ((0, 1), (65_535, 1)), ((0, 1), (65_536, 1)), ((70_000, 5), (69_999, 5)), ((70_000, 5), (70_000, 5)), ((0, 200_001), (199_999, 2))]
    for _ in range(150):
        near = lambda at: (min(200_000, max(0, at + dice.randrange(-70_000, 70_000))), dice.randrange(1, 60))
        first = near(100_000)
        pairs.append((first, near(first[0])))
    for one, two in pairs:
        table.append((("both", "data", *one, *two), " ".join(data[at:at + n].hex() if at + n <= len(data) else f"error {SRC_TOO_SHORT}" for at, n in (one, two))))
    table += [(("load", "empty", 0, 0), ""), (("load", "empty", 0, 1), f"error {SRC_TOO_SHORT}"), (("load", "huge", 4_999_999_996, 4), b"last".hex()),
              (("load", "missing", 0, 0), "error 2"), (("load", "data/x", 0, 0), "error 20"), (("load", "", 0, 0), "error 2"), (("facts", "missing"), "error 2")]
    if os.getuid():
        table.append((("load", "locked", 0, 1), "error 13"))
    for name in ("data", "empty", "huge", "."):
        s = os.stat(folder / name)
        table.append((("facts", name), f"{s.st_mode} {s.st_nlink} {s.st_uid} {s.st_gid} {s.st_size} {s.st_mtime_ns // 10 ** 9} {s.st_mtime_ns % 10 ** 9} "))
    return table


def meanwhile(program, folder):
    """Files that somebody changes while they're read: (what happens, what the driver says then)."""
    path = folder / "changing"
    original = bytes(range(256)) * 1000

    def cut():
        os.truncate(path, 100)

    def grow():
        with open(path, "ab") as f:
            f.write(b"more")

    def grow_unseen():  # and put its date back
        date = path.stat().st_mtime_ns
        grow()
        os.utime(path, ns=(date, date))

    def rewrite_at_once():  # the same length, and a date that's later by the least there is
        date = path.stat().st_mtime_ns
        path.write_bytes(original[::-1])
        os.utime(path, ns=(date + 1, date + 1))

    def replace():
        (folder / "other").write_bytes(original)
        os.utime(folder / "other", ns=(0, 0))
        os.replace(folder / "other", path)

    wrong = []
    for job, change, want in (
            (("twice", "changing", 0, 1), None, ["00", "ready", "ff error 0"]),
            (("twice", "changing", 0, 1), cut, ["00", "ready", f"error {SRC_TOO_SHORT} error {SRC_CHANGED}"]),
            (("twice", "changing", 0, 1), grow, ["00", "ready", f"ff error {SRC_CHANGED}"]),
            (("again", "changing"), None, ["ready", "error 0"]),
            (("again", "changing"), grow, ["ready", f"error {SRC_CHANGED}"]),
            (("again", "changing"), grow_unseen, ["ready", f"error {SRC_CHANGED}"]),
            (("again", "changing"), rewrite_at_once, ["ready", f"error {SRC_CHANGED}"]),
            (("again", "changing"), replace, ["ready", f"error {SRC_CHANGED}"]),
            (("again", "changing"), lambda: path.unlink(), ["ready", "error 2"])):
        path.write_bytes(original)
        p = subprocess.Popen([program, *map(str, job)], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        out = b""
        while b"ready\n" not in out and (piece := os.read(p.stdout.fileno(), 4096)):
            out += piece
        if change:
            change()
        rest, _ = p.communicate(b"x", timeout=20)
        # `twice` says what it loaded first on the line of `ready`
        said = (out + rest).decode().replace("ready", "\nready").split()
        if " ".join(said) != " ".join(" ".join(want).split()) or p.returncode:
            wrong.append(f"{job[0]} with {getattr(change, '__name__', 'nothing')}: exit {p.returncode}, {said}, and should be {want}")
    return wrong


def output(program, folder):
    """A lot of output, and output that nobody takes."""
    wrong = []
    many = ["real", "/"] * 30_000
    r = subprocess.run([program, *many], cwd=folder, capture_output=True)
    if r.stdout != b"/\n" * 30_000:
        wrong.append(f"30,000 lines come out as {len(r.stdout)} bytes")
    with open("/dev/full", "w") as full:
        r = subprocess.run([program, *many], cwd=folder, stdout=full, stderr=subprocess.PIPE)
    if (r.returncode, r.stderr) != (2, b""):
        wrong.append(f"with a full disk it exits {r.returncode}")
    read, write = os.pipe()
    os.close(read)
    r = subprocess.run([program, *many], cwd=folder, stdout=write, stderr=subprocess.PIPE)
    os.close(write)
    if (r.returncode, r.stderr) != (2, b""):
        wrong.append(f"with nobody to read it exits {r.returncode}")
    return wrong


def try_io(program):
    with tempfile.TemporaryDirectory(prefix="npkar-units-") as name:
        folder = pathlib.Path(name).resolve()
        dice = random.Random(2026)
        tables = {"paths": paths(folder, dice), "numbers": numbers(dice), "loading": loading(folder, dice)}
        wrong = [line for what, table in tables.items() for line in compare(what, program, folder, table)]
        wrong += meanwhile(program, folder) + output(program, folder)
        (folder / "locked").chmod(0o600)
        return wrong, sum(map(len, tables.values())) + 12


# --- src/read ------------------------------------------------------------------------------------


def places(data):
    """Where the headers of all members are, and that of the first index or 0: by the sizes alone."""
    at, index, found = 8, 0, []
    while at < len(data):
        field, size = data[at:at + 16].rstrip(b" "), int(data[at + 48:at + 58])
        behind = data[at + 60:at + 80]
        if field in (b"/", b"/SYM64/") or (field == b"#1/12" and behind.startswith(b"__.SYMDEF")):
            index = index or at
        elif field != b"//":
            found.append(at)
            size = 0 if data.startswith(THIN) else size
        at += 60 + size + size % 2
    return index, found


def told(kind, data, members, called=None, contents=None):
    """The line for an archive that has these members."""
    index, headers = places(data)
    assert len(headers) == len(members)
    line = f"{kind} {index}"
    for i, (m, at) in enumerate(zip(members, headers)):
        held = m.data if contents is None else contents[i]
        name = m.raw_name().hex()
        line += (f" | .{name} .{called[i].encode().hex() if called else name} {at} {m.inside} {m.date} {m.uid} {m.gid} {m.mode} 0 {len(m.data)} "
                 + (held if isinstance(held, str) else "." + held.hex()))
    return line


def some_name(dice):
    length = dice.choice([1, 2, 3, 14, 15, 16, 17, dice.randrange(1, 60)])
    name = "".join(dice.choice("ab/ .ü\n#17-_") for _ in range(length)).strip("/") or "x"
    while len(name.encode()) > 15 and "/\n" in name:  # that would end its row
        name = name.replace("/\n", "n")
    return name


def some_members(dice, make, prefix=""):
    members = []
    for _ in range(dice.randrange(7)):
        name = some_name(dice)
        m = Member(name, dice.randbytes(dice.randrange(40)), None, dice.choice([0, 1, -1, 1234567890, 999999999999, dice.randrange(10 ** 10)]),
                   dice.choice([0, 1000, 999999]), dice.choice([0, 100, 999999]), dice.choice([0, 0o644, 0o100755, 0o77777777]))
        if dice.random() < 0.4:
            m.symbols = [prefix + dice.choice(["foo", "bar", "a_longer_name"]) for _ in range(dice.randrange(1, 4))]
            m.data = make(*m.symbols)
        members.append(m)
    return members


def every_kind(folder, dice):
    """Archives that the model writes, and the members that went into them."""
    table = []

    def add(kind, data, members, **more):
        name = f"r{len(table)}.a"
        (folder / name).write_bytes(data)
        table.append(((name,), told(kind, data, members, **more)))

    for _ in range(60):
        members = some_members(dice, objects.elf)
        for options in ({}, {"index": False}, {"wide": True}):
            add("Gnu", model.gnu(members, **options), members)
        for options in ({}, {"index": False}, {"wide": True}):
            data = model.bsd(members, **options)
            add("Bsd" if members else "Gnu", data, members)
        for_windows = some_members(dice, objects.coff)
        add("Coff", model.coff(for_windows), for_windows)
        for_macos = some_members(dice, objects.macho, "_")
        filled = [replace(m, data=model.padded(m.data, 8)) for m in for_macos]
        for options in ({}, {"wide": True}):
            data = model.bsd(for_macos, darwin=True, **options)
            sure = options or any(m.symbols for m in for_macos)
            add("Darwin" if sure else "Bsd", data, filled)
        data = model.bsd(for_macos, darwin=True, index=False)
        add("Darwin" if any(m.symbols for m in for_macos) else "Bsd" if for_macos else "Gnu", data, filled)
    # An index of Windows's or the BSDs' tools alone tells the kind as well.
    add("Coff", model.coff([]), [])
    add("Darwin", model.bsd([], darwin=True, wide=True), [])
    for name in ("__.SYMDEF", "__.SYMDEF SORTED"):
        o = Member("o.o", b"1\n")
        data = MAGIC + header(name, 8, mode=0) + bytes(8)
        (folder / "old").write_bytes(data + header("o.o", 2) + b"1\n")
        table.append((("old",), f"Bsd 8 | .{b'o.o'.hex()} .{b'o.o'.hex()} 76 0 0 0 0 420 0 2 .310a"))
    return table


def thin_archives(folder, dice):
    """Members that are files and members of other archives, seen from another directory."""
    table = []
    (folder / "lib/deep").mkdir(parents=True)
    (folder / "obj").mkdir()
    inner = [Member("m1", b"one\n", date=5, uid=6, gid=7, mode=0o600), Member("a_name_with_more_than_15_bytes", b"two\n"), Member("m3", b"")]
    for name, data in (("gnu.a", model.gnu(inner)), ("bsd.a", model.bsd(inner)), ("coff.a", model.coff(inner))):
        (folder / "lib" / name).write_bytes(data)
    (folder / "lib/deep/thin.a").write_bytes(model.gnu([Member("../../obj/f", b"0123")], thin=True))
    (folder / "obj/f").write_bytes(b"what it has now")
    whole = str(folder / "obj/f")

    def add(name, members, called, contents, there=None):
        data = model.gnu(there or members, thin=True)
        (folder / "lib" / name).write_bytes(data)
        table.append(((f"lib/{name}",), told("GnuThin", data, members, called, contents)))

    add("files.a", [Member("../obj/f", b"0123", date=9), Member(whole, b""), Member("gone", b"1")], ["lib/../obj/f", whole, "lib/gone"],
        [b"what it has now"] * 2 + ["- NPKAR-FILE-001"])
    add("empty.a", [], [], [])
    add("folder.a", [Member("deep", b"")], ["lib/deep"], ["- NPKAR-FILE-003"])
    for name in ("gnu.a", "bsd.a", "coff.a"):
        _, at = places((folder / "lib" / name).read_bytes())
        members = [replace(m, name=name, inside=p) for m, p in zip(inner, at)]
        # What the thin archive says of them doesn't count
        add(f"in_{name}", members, [m.name for m in inner], [m.data for m in inner], [replace(m, data=b"other", date=0) for m in members])
        # Three that aren't there, between two that are
        lost = [replace(members[0], inside=p, data=b"x") for p in (9, at[1] + 1, 100_000)]
        add(f"lost_in_{name}", [members[1], *lost, members[2]], [inner[1].name, *[f"lib/{name}:{m.inside}" for m in lost], inner[2].name],
            [b"two\n", *["- NPKAR-ARC-004"] * 3, b""])
    f = Member("deep/thin.a", b"0123", inside=places((folder / "lib/deep/thin.a").read_bytes())[1][0])
    add("through.a", [Member("deep/../../obj/f", b"0123")], ["lib/deep/../../obj/f"], [b"what it has now"], [f])
    again = [replace(f, name="through.a", inside=places((folder / "lib/through.a").read_bytes())[1][0])]
    add("too_deep.a", again, [f"lib/through.a:{again[0].inside}"], ["- NPKAR-ARC-004"])
    (folder / "lib/text").write_text("!<arch>")
    others = [Member("missing.a", b"1", inside=8), Member("text", b"1", inside=8), Member("deep", b"1", inside=8)]
    add("others.a", others, [f"lib/{m.name}:8" for m in others], ["- NPKAR-FILE-001", "- NPKAR-ARC-001", "- NPKAR-ARC-001"])
    many = []
    for i in range(3 * FEW):
        (folder / f"lib/many{i}.a").write_bytes(model.gnu([replace(inner[0], name=f"m{i}")]))
        many.append(Member(f"many{i}.a", b"one\n", date=5, uid=6, gid=7, mode=0o600, inside=8))
    add("many.a", many + many, [f"m{i}" for i in range(3 * FEW)] * 2, [b"one\n"] * (6 * FEW))
    data = model.gnu([Member("itself.a", b"1", inside=8)], thin=True)
    (folder / "lib/itself.a").write_bytes(data)
    table.append((("lib/itself.a",), "error NPKAR-ARC-009 -1"))
    return table


def damaged(folder, dice):
    """One header that makes no sense, behind one that does: the error says where it is."""
    good = MAGIC + header("a/", 1) + b"1\n"
    names = header("//", 20, None, None, None, None) + b"a_name_in_the_table\n"
    table = []

    def add(data, want):
        name = f"d{len(table)}.a"
        (folder / name).write_bytes(data)
        table.append(((name,), want))

    for size in (1, 30, 59):
        add(good + header("b/", 2)[:size], f"error NPKAR-ARC-003 {len(good)}")
    add(good + header("b/", 2) + b"1", f"error NPKAR-ARC-003 {len(good)}")
    add(good + header("b/", 9999999999), f"error NPKAR-ARC-003 {len(good)}")
    for field in ("/0", "/1", "/20", "/x", "//b", "/-1", "/0:x", "/999999999999999", "#1/3"):
        add(good + header(field, 2) + b"2\n", f"error NPKAR-ARC-004 {len(good)}")
    table.append((("colon.a",), f"Gnu 0 | .{b'long_name_in_the_table'.hex()} .{b'long_name_in_the_table'.hex()} 92 0 0 0 0 420 0 1 .31"))
    (folder / "colon.a").write_bytes(MAGIC + header("//", 24, None, None, None, None) + b"long_name_in_the_table/\n" + header("/0:8", 1) + b"1\n")
    add(good + names + header("/0", 2) + b"2\n", f"Gnu 0 | .61 .61 8 0 0 0 0 420 0 1 .31 | .{b'a_name_in_the_table'.hex()} .{b'a_name_in_the_table'.hex()} {len(good) + 80} 0 0 0 0 420 0 2 .320a")  # only the table ends the name
    add(good + names + header("/20", 2) + b"2\n", f"error NPKAR-ARC-004 {len(good) + 80}")  # and that's its end
    for ends in (b"x\n", b"`x", b"`\r", b"  "):
        add(good + header("b/", 2)[:58] + ends + b"2\n", f"error NPKAR-ARC-004 {len(good)}")
    for text in ("", "x", "-1", "1x", "1 1", "+1", "0x1", "- 1"):
        add(good + header("b/", 2)[:48] + text.encode().ljust(10) + b"`\n1\n", f"error NPKAR-ARC-004 {len(good)}")
    add(good + b"\n" * 60, f"error NPKAR-ARC-004 {len(good)}")
    add(good + b"\n" * 58 + b"x", f"error NPKAR-ARC-003 {len(good)}")
    add(good + b"\n" * 59, f"Gnu 0 | .61 .61 8 0 0 0 0 {0o644} 0 1 .31")
    add(good[:-1], f"Gnu 0 | .61 .61 8 0 0 0 0 {0o644} 0 1 .31")
    for data in (b"", b"!<arch>", b"!<arch>\r", b"\n!<arch>\n"):
        add(data, "error NPKAR-ARC-001 -1")
    add(b"<bigaf>\n" + bytes(200), "error NPKAR-ARC-002 -1")
    for at, width, spot in ((16, 12, 0), (28, 6, 1), (34, 6, 2), (40, 8, 3)):
        for text, value in (("", 0), ("7", 7), (" 7", 7), ("7".rjust(width), 7), ("x", None), ("-", None), ("7 7", None), ("-7", -7 if spot == 0 else None), ("+7", None)):
            values = [0, 0, 0, 0o644]
            values[spot] = value or 0
            head = header("b/", 1)
            add(MAGIC + head[:at] + text.encode().ljust(width) + head[at + width:] + b"1\n",
                f"Gnu 0 | .62 .62 8 0 {' '.join(map(str, values))} {int(value is None)} 1 .31")
    return table


def try_read(program):
    with tempfile.TemporaryDirectory(prefix="npkar-units-") as name:
        folder = pathlib.Path(name).resolve()
        dice = random.Random(2026)
        tables = {"every kind": every_kind(folder, dice), "thin": thin_archives(folder, dice), "damaged": damaged(folder, dice)}
        return [line for what, table in tables.items() for line in compare(what, program, folder, table)], sum(map(len, tables.values()))


# --- src/objects ---------------------------------------------------------------------------------


def said_of(name, kind, symbols):
    """What the driver says of an object."""
    return "\n".join([f"{name}: {kind}", *[". " + s.encode().hex() for s in (symbols if kind != "file" else [])]])


def random_elf(dice, most=8, types=range(11)):
    """An ELF object of any width and order, and the names that it offers."""
    rows = [(dice.choice(["foo", "bar", "a_longer_name", "", "ü", "g@@V1"]) + str(i), dice.choice([0, 1, 1, 2, 10, 13]), dice.choice([0, 1, 1, 0xFFF1, 0xFFF2]),
             dice.randrange(4), dice.choice(types)) for i in range(dice.randrange(most))]
    data = objects.elf(*rows, bits=dice.choice([32, 64]), order=dice.choice("<>"), machine=dice.randrange(300), extra=dice.randbytes(dice.randrange(100)),
                       extended=dice.random() < 0.2)
    rows.sort(key=lambda row: row[1] != 0)  # local ones come first
    return data, [name for name, binding, section, *_ in rows if binding in (1, 2, 10) and section or section == 0xFFF2]


def elsewhere(data, section, by):
    """An ELF object, lowest byte first, that says of a section that it's `by` bytes further on, or with None of the headers
    of all sections."""
    wide = data[4] == 2
    at = (40 if wide else 32) if section is None else struct.unpack_from("<Q" if wide else "<I", data, 40 if wide else 32)[0] + section * (64 if wide else 40) + (24 if wide else 16)
    form = "<Q" if wide else "<I"
    data = bytearray(data)
    struct.pack_into(form, data, at, struct.unpack_from(form, data, at)[0] + by)
    return bytes(data)


def random_coff(dice, most=8, windows=False, sections=(0, 0, 1, 1, -1, -2, 77), names=("foo", "exactly8", "longer_than_8", "", "ü"),
                records=(0, 0, 0, 1, 3), machines=(0x14C, 0x8664, 0x1C0, 0x1C2, 0x1C4, 0xAA64, 0xA641, 0xA64E)):
    """The same for Windows. An archive of the kind of Windows lists weak symbols that are elsewhere too."""
    big = dice.random() < 0.4
    rows = [(dice.choice(names) + (str(i) if i % 3 else ""), dice.choice([2, 2, 2, 105, 3, 6, 0, 103]),
             dice.choice(sections), dice.choice([0, 0, 16]), dice.choice(records)) for i in range(dice.randrange(most))]
    data = objects.coff(*rows, machine=dice.choice(machines), big=big)
    return data, [name for name, storage, section, value, _ in rows if storage in (2, 105) and (section not in (0, 77) or value or (windows and storage == 105))]


def random_import(dice, most=8):
    name, data, machine = dice.choice(["func", "_func@4", "?f@@YAHXZ", "#func", "?f@@$$hYAHXZ", "x" * 300]), dice.random() < 0.3, dice.choice([0x14C, 0x8664, 0xAA64, 0xA641, 0xA64E])
    if machine in (0xA641, 0xA64E):  # what such a function is called in C
        plain = {"#func": "func", "?f@@$$hYAHXZ": "?f@@YAHXZ"}.get(name, name)
        return objects.coff_import(name, data=data, machine=machine), ["__imp_" + plain] + ([] if data else [plain, "__imp_aux_" + plain, name])
    offered = ["__imp_" + name] + ([] if data else [name])
    return objects.coff_import(name, data=data, machine=machine, kind=dice.randrange(5)), offered


def random_macho(dice, most=8):
    """The same for macOS, with either byte order."""
    rows = [(dice.choice(["_foo", "_a_longer_name", "", "_ü"]) + str(i), dice.choice([0x0F, 0x01, 0x0E, 0x00, 0x1F, 0x03, 0x0B, 0x2F, 0xE1, 0x1E]), dice.randrange(3),
             dice.choice([0, 0, 1, 2 ** 31])) for i in range(dice.randrange(most))]
    data = objects.macho(*rows, bits=dice.choice([32, 64]), order=dice.choice("<>"))
    return data, [name for name, kind, _, value in rows if kind & 1 and not kind & 0xE0 and (kind & 0x0E or value)]


def random_gcc(dice, most=8, packed=True):
    """An ELF object with GCC's own code: its lists count, and the table of the object doesn't. GCC's plugin, which GNU ar asks, dies of a
    `packed` list, that is one of which the section only has the name."""
    rows = [[(dice.choice(["foo", "bar", "_Z1fv", "ü"]) + str(dice.randrange(most)), dice.randrange(5), dice.choice(["", "group"])) for i in range(dice.randrange(most))]
            for _ in range(dice.choice([1, 1, 2, 3]))]
    more = dice.randrange(2)
    others = [(".text.gnu", 1, 6, b"x"), *([(".gnu.lto_.ext_symtab.1", 1, 0, b"\1\2")] * more), *([(".gnu.lto_.symtab.packed", 1, 0x800, b"packed")] if packed else [])]
    lists = [objects.gcc_list(*names, part=f"{i:x}") for i, names in enumerate(rows)]
    data = objects.elf("slim", ("local", 0), bits=dice.choice([32, 64]), order=dice.choice("<>"), more=[*others, *lists], extended=dice.random() < 0.2,
                       table=dice.random() < 0.8)
    # With several sections of symbols, a name counts once, where it stands first, and any of them may define it
    found = [(name, kind in (0, 1, 4)) for names in rows for name, kind, _ in names]
    if len(rows) + more > 1:
        defined = {}
        for name, here in found:
            defined[name] = defined.get(name, False) or here
        found = list(defined.items())
    return data, [name for name, defined in found if defined], "ELF"


def random_bitcode(dice, most=8):
    """LLVM's own code, bare or in an ELF object: functions, variables, aliases and ifuncs, in this order in each module."""
    modules, offered = [], []
    for i in range(dice.choice([1, 1, 1, 2, 3])):
        rows = [(dice.choice(["foo", "\1raw", "llvm.gone", "?cxx", "ü", "x" * 70]) + f"{i}_{k}", dice.choice([8, 8, 7, 7, 14, 18]), dice.choice([0, 0, 0, 1, 3, 7, 8, 9, 12, 13, 14, 16, 19]),
                 dice.random() < 0.8) for k in range(dice.randrange(most))]
        manner = dice.choice("eowxm")
        text = dice.choice(["", "", f".globl t{i}\nt{i}: nop"])
        modules.append((rows, f"e-m:{manner}-p:64:64", text))
        for record in (8, 7, 14, 18):
            for name, sort, linkage, defined in rows:
                if sort == record and (defined or record in (14, 18)) and linkage not in (3, 9, 12, 13, 14) and not name.startswith("llvm."):
                    in_front = "_" if manner == "o" or manner == "x" and name[0] != "?" else ""
                    offered.append(name[1:] if name[0] == "\1" else in_front + name)
        offered += [f"t{i}"] if text else []
    data = objects.bitcode(*modules, wrapper=dice.random() < 0.2, forms=dice.random() < 0.5)
    if dice.random() < 0.3:
        return objects.elf("machine_code", more=[(".llvm.lto", dice.choice([1, 0x6FFF4C0C]), 0, data), (".llvm.lto_other", 1, 0, b"x")]), offered, "ELF"
    return data, offered


# Assembly in LLVM's code, and what it offers. LLVM has the same names, in the order of a table of its own.
ASSEMBLY = [
    (".globl zeta\nzeta:\n.globl alpha\nalpha: ret\n.globl missing\n.weak wk\nwk:\n.weak wu\nlocal1:\n.globl zz9\nzz9:", ["zeta", "alpha", "wk", "zz9"]),
    (".globl a1,b1 , c1\na1: b1: nop; c1:\n .set s1, 5\n .globl s1\n .globl s2\ns2 = 7\n.comm cm,4\n.globl e1\n.equ e1, a1\n.globl e2\n.equiv e2, a1",
     ["a1", "b1", "c1", "s1", "s2", "e1", "e2"]),
    (".global q1\n.global \"q 2\"\n\"q 2\": nop\nq1: # .globl no\n/* .globl no2\nno2: */ nop // x\n.globl no3 # c\nno3:nop\n.symver q1, q1@V1\n.hidden q1",
     ["q1", "q 2", "no3", "q1@V1"]),
    ("call u\n.globl g1\n g1:jmp u\n .weakref wr, u\n.globl common1\n.comm common1,8,8\n.data\n.globl d1\nd1: .long g1\n.string \"x: .globl no; no: \\\"\"\n1: jmp 1b",
     ["g1", "common1", "d1"]),
    (".comm only,4\n.weak wcomm\n.comm wcomm,4\n.globl later\n.set later, nowhere\n.globl dot\ndot = .\n.symver nowhere, nowhere@V2\n.globl a$b.c_d\na$b.c_d:",
     ["wcomm", "later", "dot", "a$b.c_d"]),
    (".globl _a1, _a2\n_a1: ## c\n_a2: nop ## .globl no\n.zerofill __DATA,__common,_zf,4,2\n.globl _zf\n.weak_definition _wd\n.globl _wd\n_wd:", ["_a1", "_a2", "_zf", "_wd"]),
    (".symver first,first@@V1\n.globl first", ["first@@V1"]), (".globl u\n.symver u,u@V2", []), ('.globl "a\0b"\n"a\0b":', []), (".string \"a\\\"; .globl no; no: \"", []), (".string \"a\\\"\n.globl no\nno: \"\n.globl x\nx:", ["x"]), ("", []), ("/* never ends", []), (".globl", []), (".globl x\nx:\n.string \"", ["x"]), (".symver a", []),
]

RANDOM_OBJECTS = {"bitcode": random_bitcode, "GCC": random_gcc, "Mach-O": random_macho, "ELF": random_elf, "COFF": random_coff, "import": random_import}


@functools.cache  # they take longer to make than npkar takes to read them
def random_objects():
    """200 objects of each kind, a large one, and files that are none: name to contents, kind and names."""
    dice, made = random.Random(2026), {}
    for kind, make in RANDOM_OBJECTS.items():
        for i in range(200):
            data, symbols, *called = make(dice)  # and what the driver calls it, if that isn't `kind`
            made[f"{kind}{i}"] = (data, *(called or [kind]), symbols)
        data, symbols, *called = make(dice, 70_000)
        made[f"{kind}-large"] = (data, *(called or [kind]), symbols)
    many = objects.elf("foo")
    many = many[:60] + b"\xff\0" + many[62:]  # so many sections that their headers would go on behind the end
    lists = [objects.gcc_list("one", "two")]
    for wrong in (lists[0][3][:-1], lists[0][3] + b"x", lists[0][3].replace(b"two", b"\0wo"), lists[0][3].replace(b"two\0\0\0", b"two\0\0\5"), b"no list"):
        lists.append((*lists[0][:3], wrong))
    lists.append(objects.gcc_list("one", ("", 0, "group")))
    broken = [objects.elf("foo", more=[lists[0], wrong]) for wrong in lists[1:]]
    code = objects.bitcode((["foo", "bar"], "e-m:e", ""))
    broken += [objects.bitcode((["foo"], "e-m:e", ""), version=1), objects.bitcode((["foo"], "e-m:e", ""), short=1), objects.bitcode((["foo"], "e-m:e", ""), away=2 ** 40), objects.bitcode((["a", "fo\0o"], "e-m:e", "")), code[:-8], code[:4], code + b"x", code + b"text" * 9, objects.bitcode(), code[:60] + b"\xff" * 8 + code[68:]]
    name, rows = b".gnu.lto_.symtab.0\0", b"".join(b"s%d\0\0" % i + bytes(14) for i in range(20))  # fifty sections with one list: together they're longer than the object
    head = struct.pack("<HHIIIHH", 0x8664, 50, 0, 20 + 40 * 50 + len(rows), 0, 0, 0)
    made["lists over each other"] = head + struct.pack("<8s4I2I2HI", b"/4", 0, 0, len(rows), 20 + 40 * 50, 0, 0, 0, 0, 0) * 50 + rows + struct.pack("<I", 4 + len(name)) + name, "COFF", []
    made["unreadable code"] = objects.elf("foo", more=[(".llvm.lto", 1, 0, code[:-8])]), "ELF", ["foo"]  # then its own table counts
    other = objects.Bits()
    other.block(99, lambda: other.record(1, [2] * 20))
    broken.append(code + bytes(other.words[:-8]))  # a block behind the names that goes on behind the end
    for i, data in enumerate([*broken, many, b"", b"\x7f", b"\x7fELF", b"\x7fELF" + bytes(100), bytes(100), b"text\n" * 30]):
        made[f"file{i}"] = (data, "file", [])
    return made


def try_symbols(program):
    with tempfile.TemporaryDirectory(prefix="npkar-units-") as name:
        folder, made = pathlib.Path(name), random_objects()
        for name, (data, _, _) in made.items():
            (folder / name).write_bytes(data)
        wrong = []

        def compare_all(words, want):
            r = subprocess.run([program, *words], cwd=folder, capture_output=True, text=True, timeout=60)
            if r.returncode:
                wrong.append(f"exit {r.returncode} with {words[:2]}")
            elif r.stdout != "\n".join(want) + "\n":
                there = r.stdout.splitlines()
                line = next((i for i, (a, b) in enumerate(zip(there, "\n".join(want).splitlines())) if a != b), len(there))
                wrong.append(f"{words[0]}... differs in line {line}: {there[line:line + 1]} for {chr(10).join(want).splitlines()[line:line + 1]}")

        compare_all(list(made), [said_of(name, kind, symbols) for name, (_, kind, symbols) in made.items()])
        dice, listed = random.Random(7), []
        for i in range(100):
            data, symbols = random_coff(dice, windows=True)
            (folder / f"w{i}").write_bytes(data)
            listed.append(said_of(f"w{i}", "COFF", symbols))
        compare_all(["+", *[f"w{i}" for i in range(100)]], listed)
        for how in range(6):  # only 3 says that the symbol is another name for something
            data = objects.coff(("weak", 105, 0, 0, 1), ("weak_here", 105, 1, 0, 1), "b")
            (folder / f"how{how}").write_bytes(data.replace(struct.pack("<II", 0, 3), struct.pack("<II", 0, how)))
        compare_all(["+", *[f"how{how}" for how in range(6)]], [said_of(f"how{how}", "COFF", ["weak", "weak_here", "b"] if how == 3 else ["b"]) for how in range(6)])
        compare_all([f"how{how}" for how in range(6)], [said_of(f"how{how}", "COFF", ["weak_here", "b"]) for how in range(6)])
        for i, (text, _) in enumerate(ASSEMBLY):
            (folder / f"s{i}").write_bytes(objects.bitcode((["first"], "e-m:e", text)))
        compare_all([f"s{i}" for i in range(len(ASSEMBLY))], [said_of(f"s{i}", "bitcode", ["first", *names]) for i, (_, names) in enumerate(ASSEMBLY)])
        # The same in one archive, and cut to half: then the tables lie in the next member, and that's no place for them
        members = [Member(name, data) for name, (data, _, _) in made.items()]
        (folder / "x.a").write_bytes(model.gnu(members))
        at = places((folder / "x.a").read_bytes())[1]
        compare_all(["@", "x.a"], [said_of(f"x.a({p})", kind, symbols) for p, (_, kind, symbols) in zip(at, made.values())])
        halves = [m for m in members if made[m.name][2] and len(m.data) < 5000]
        (folder / "y.a").write_bytes(model.gnu([replace(m, data=m.data[:len(m.data) // 2]) for m in halves]))
        at = places((folder / "y.a").read_bytes())[1]
        compare_all(["@", "y.a"], [said_of(f"y.a({p})", "file", []) for p in at])
        # Two equal objects, and the first one's tables are said to be where the second one has them
        for bits in (32, 64):
            one = objects.elf("foo", "bar", bits=bits)
            for section in (None, 2, 3):
                (folder / "z.a").write_bytes(model.gnu([Member("a", elsewhere(one, section, 60 + len(one) + len(one) % 2)), Member("b", one)]))
                compare_all(["@", "z.a"], [said_of("z.a(8)", "file", []), said_of(f"z.a({68 + len(one) + len(one) % 2})", "ELF", ["foo", "bar"])])
        for kind, one in (("Mach-O", objects.macho("foo", "bar")), ("COFF", objects.coff("foo", "bar"))):
            for at in (8,) if kind == "COFF" else (one.index(struct.pack("<II", 2, 24)) + 8, one.index(struct.pack("<II", 2, 24)) + 16):
                moved = bytearray(one)
                struct.pack_into("<I", moved, at, struct.unpack_from("<I", one, at)[0] + 60 + len(one) + len(one) % 2)
                (folder / "z.a").write_bytes(model.gnu([Member("a", bytes(moved)), Member("b", one)]))
                compare_all(["@", "z.a"], [said_of("z.a(8)", "file", []), said_of(f"z.a({68 + len(one) + len(one) % 2})", kind, ["foo", "bar"])])
        return wrong, 2 * len(made) + len(halves) + 9 + len(ASSEMBLY)


# --- src/layout and src/emit ----------------------------------------------------------------------


def letter_of(member):
    """What the driver has to know of an object: whose code it is, if it's of Windows."""
    if member.symbols is None:
        return 0
    return {0: 1, model.ARM64: "A", model.ARM64EC: "E", model.ARM64X: "E"}.get(member.machine, "X")


def spec_of(folder, number, kind, members, index=True, date=0, lengths=None):
    """Writes a list of members for tests/drive/layout.npk, and gives its name. With `lengths` nothing but places is asked for."""
    hexed = lambda text: "." + text.encode("utf-8", "surrogateescape").hex()
    lines = [f"{kind} {int(index)} {date}"]
    for i, m in enumerate(members):
        path = "-"
        if lengths is None:
            path = f"m{number}-{i}"
            (folder / path).write_bytes(m.data)
        size = len(m.data) if lengths is None else lengths[i]
        lines.append(" ".join([hexed(m.name), path, *map(str, (size, m.date, m.uid, m.gid, m.mode, m.inside, letter_of(m))), *map(hexed, m.symbols or [])]))
    (folder / f"list{number}").write_text("\n".join(lines) + "\n")
    return f"list{number}"


def model_of(kind, members, index, date, wide):
    if kind in ("Gnu", "GnuThin"):
        return model.gnu(members, index=index, thin=kind == "GnuThin", date=date, wide=wide)
    if kind == "Coff":
        return model.coff(members, index=index, date=date, wide=wide)
    return model.bsd(members, index=index, darwin=kind == "Darwin", date=date, wide=wide)


def try_layout(program):
    with tempfile.TemporaryDirectory(prefix="npkar-units-") as name:
        folder = pathlib.Path(name)
        dice, wrong, count = random.Random(2026), [], 0

        def run(specs, limit=None):
            env = {} if limit is None else {"SYM64_THRESHOLD": str(limit)}
            r = subprocess.run([program, *specs], cwd=folder, capture_output=True, text=True, env=env, timeout=60)
            if r.returncode:
                wrong.append(f"the driver ends with {r.returncode}")
            return r.stdout.splitlines()

        # Whole archives of every kind, with numbers of 32 and of 64 bits in the index
        for wide in (False, True):
            jobs = []
            for _ in range(1000):
                kind = dice.choice(["Gnu", "GnuThin", "Bsd", "Darwin", "Coff"])
                make = objects.coff if kind == "Coff" else objects.macho if kind == "Darwin" else objects.elf
                members = some_members(dice, make, "_" if kind == "Darwin" else "")
                if members and dice.random() < 0.3:
                    members[-1].name = members[0].name
                if members and dice.random() < 0.2:
                    members[0].symbols, members[0].data = [], make()  # an object without symbols
                if kind == "Coff" and dice.random() < 0.5:  # a third index, if there's code for ARM64 and other code
                    for m in (m for m in members if m.symbols is not None):
                        m.machine = dice.choice([model.ARM64, model.ARM64, model.ARM64EC, model.ARM64X, 0x8664, 0x14C])
                        m.symbols = m.symbols + dice.sample(["__IMPORT_DESCRIPTOR_dll", "__NULL_IMPORT_DESCRIPTOR", "\x7fdll_NULL_THUNK_DATA", "__IMPORT_DESCRIPTOR"], dice.randrange(3))
                if kind == "GnuThin" and members and dice.random() < 0.3:
                    members[-1].inside = dice.randrange(8, 10 ** 9)
                jobs.append((kind, members, dice.random() < 0.8, dice.choice([0, 1234567890])))
            specs = [spec_of(folder, i, *job) for i, job in enumerate(jobs)]
            said = run(specs, 0 if wide else None)
            for spec, job, line in zip(specs, jobs, said):
                got, want = (folder / f"{spec}.a").read_bytes(), model_of(*job, wide and any(m.symbols for m in job[1]) if job[0] in ("Gnu", "GnuThin") else wide and bool(job[1]))
                if got != want:
                    at = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
                    wrong.append(f"{job[0]} with {len(job[1])} members, index {job[2]}, wide {wide}: from byte {at} on it's {got[at:at + 30]}, and should be {want[at:at + 30]}")
            count += len(jobs)
        # Places beyond 4 GiB, which no test can write. The index gets 64 bits if a header is at 2^32 or behind it: with GNU ar's kind one that the
        # index lists, and with the others the last one of all.
        members = [Member("big", b""), Member("o.o", b"", ["foo"]), Member("text", b"")]
        for kind in ("Gnu", "Bsd", "Darwin", "Coff"):
            def lay_out(first_len):
                bits_and_len, headers = run([spec_of(folder, f"large{kind}", kind, members, lengths=[first_len, 0, 0])])[0].split(" | ")
                return int(bits_and_len.split()[0]), [int(n) for n in headers.split()]

            _, small = lay_out(0)
            for number in (1, 2):
                for away in (-8, 0, 8):
                    bits, headers = lay_out(2 ** 32 - small[number] + away)
                    with_32_bits = [n - (headers[0] - small[0]) for n in headers]
                    if bits != (64 if with_32_bits[1 if kind == "Gnu" else 2] >= 2 ** 32 else 32):
                        wrong.append(f"{kind}: with headers at {with_32_bits} the index has {bits} bits")
                    count += 1
        # A negative date takes a place for its sign
        spec = spec_of(folder, "old", "Gnu", [Member("o", b"1", None, -5)])
        run([spec])
        if (folder / f"{spec}.a").read_bytes() != model.gnu([Member("o", b"1", None, -5)]):
            wrong.append("a date before 1970 isn't written as it should be")
        # What doesn't fit into a header is said before anything is written
        one = Member("o", b"")
        for i, (member, length, want) in enumerate(((one, 9_999_999_999, ""), (one, 10_000_000_000, "NPKAR-ARC-010"), (replace(one, date=10 ** 12), 0, "NPKAR-ARC-010"),
                                                   (replace(one, date=-10 ** 11), 0, "NPKAR-ARC-010"), (replace(one, date=10 ** 12 - 1), 0, ""))):
            for kind in ("Gnu", "GnuThin"):
                said = run([spec_of(folder, f"wide{i}{kind}", kind, [member], lengths=[length])])[0]
                if (said if said.startswith("NPKAR") else "") != want:
                    wrong.append(f"{kind}, {member}, {length} bytes: {said}, and it should be {want or 'a layout'}")
                count += 1
        return wrong[:8], count


def try_commit(program):
    """The new archive takes the place of the old one in one step, where that's possible without a loss."""
    wrong, count = [], 0
    old = model.gnu([Member("old", b"what was there\n" * 9)])
    members = [Member("a", b"1\n"), Member("o.o", objects.elf("foo"), ["foo"]), Member("large", bytes(range(256)) * 1000)]
    new = model.gnu(members)

    def job(what, prepare, *, before=None, shell="", want=new, code=0, same_file=False, says="", mode=None, at="x.a"):
        """Lays `new` over what `prepare` has made of x.a. `shell` stands in front of the driver's call."""
        nonlocal count
        count += 1
        with tempfile.TemporaryDirectory(prefix="npkar-units-") as name:
            folder = pathlib.Path(name) / "in"
            folder.mkdir()
            lists = pathlib.Path(name) / "lists"
            lists.mkdir()
            spec = spec_of(lists, 0, "Gnu", members)
            (lists / spec).write_text((lists / spec).read_text().replace(" m0-", f" {lists}/m0-"))
            if before is not None:
                (folder / "x.a").write_bytes(before)
                (folder / "x.a").chmod(0o644)
            prepare(folder)
            inode = (folder / "x.a").stat().st_ino if (folder / "x.a").exists() else 0
            attributes = set(os.listxattr(folder / "x.a")) if inode else set()
            files = set(os.listdir(folder))
            r = subprocess.run(["bash", "-c", f'umask 022; {shell} "$@"', "bash", program, "--at", at, lists / spec], cwd=folder, capture_output=True, text=True, timeout=60)
            folder.chmod(0o755)
            got = (folder / "x.a").read_bytes() if (folder / "x.a").exists() else None
            faults = [f"it ends with {r.returncode}, and not {code}: {r.stdout[-200:]}{r.stderr[-200:]}"] if r.returncode != code else []
            faults += ["the archive isn't what it should be"] if got != want else []
            faults += [f"it doesn't say {says!r}: {r.stdout[-300:]}"] if says not in r.stdout else []
            more = {name for name in set(os.listdir(folder)) - files - {"x.a"} if (folder / name).stat().st_size}  # the shell makes empty ones
            faults += [f"these files are there too: {more}"] if more else []
            if inode and got is not None:
                faults += ["it hasn't the attributes that it had"] if set(os.listxattr(folder / "x.a")) != attributes else []
                faults += [f"the file is {'another' if same_file else 'the same'} one"] if ((folder / "x.a").stat().st_ino == inode) != same_file else []
            if mode is not None:
                faults += [f"its mode is {(folder / 'x.a').stat().st_mode & 0o7777:o}"] if (folder / "x.a").stat().st_mode & 0o7777 != mode else []
            wrong.extend(f"{what}: {fault}" for fault in faults)

    nothing = lambda folder: None
    hide = "unshare -rm bash -c 'mount -t tmpfs none /proc && exec \"$@\"' bash"       # then a file without a name can't get one
    bind = "unshare -rm bash -c 'mount --bind x.a x.a && exec \"$@\"' bash"            # nothing can be moved over a file that's mounted
    job("a new archive", nothing, mode=0o644)
    job("a new archive without /proc", nothing, shell=hide, mode=0o644)
    job("another one", nothing, before=old, mode=0o644)
    job("another one without /proc", nothing, before=old, shell=hide)
    job("its mode", lambda folder: (folder / "x.a").chmod(0o2741), before=old, mode=0o2741)
    job("through a link", lambda folder: os.symlink("x.a", folder / "link"), before=old, at="link")
    job("through a link to nothing yet", lambda folder: os.symlink("x.a", folder / "link"), at="link")
    job("a second name", lambda folder: os.link(folder / "x.a", folder / "same.a"), before=old, same_file=True)
    job("attributes", lambda folder: os.setxattr(folder / "x.a", "user.of_mine", b"1"), before=old)
    job("a file that's mounted", nothing, before=old, shell=bind, same_file=True)
    job("a longer one before", lambda folder: os.link(folder / "x.a", folder / "same.a"), before=old + bytes(10 ** 6), same_file=True)
    if os.getuid():
        job("no right to write", lambda folder: (folder / "x.a").chmod(0o444), before=old, want=old, code=2, same_file=True, says="NPKAR-FILE-002")
        job("no right in the directory", lambda folder: folder.chmod(0o555), before=old, want=old, code=2, same_file=True, says="NPKAR-FILE-002")
    job("no directory", nothing, want=None, code=2, at="missing/x.a", says="NPKAR-FILE-002")
    limit = "trap '' XFSZ; ulimit -f 100; exec"  # writing fails in the middle, as with a full disk
    job("no room for a new one", nothing, want=None, code=2, shell=limit, says="NPKAR-FILE-002")
    job("no room for another one", nothing, before=old, want=old, code=2, shell=limit, same_file=True, says="NPKAR-FILE-002")
    job("no room, and a name from the start", nothing, before=old, want=old, code=2, shell="trap '' XFSZ; ulimit -f 100; exec " + hide, same_file=True, says="NPKAR-FILE-002")
    job("spare names that are taken", nothing, before=old, shell="for i in 0 1 2; do touch .npkar-$$-$i; done; exec")
    return wrong[:8], count


# --- running them ------------------------------------------------------------------------------------

DRIVERS = {"units/try_io": try_io, "units/try_read": try_read, "drive/symbols": try_symbols, "drive/layout": lambda program: tuple(a + b for a, b in zip(try_layout(program), try_commit(program)))}
DRIVER_OF = {"src/io": "units/try_io", "src/read": "units/try_read", "src/objects": "drive/symbols", "src/layout": "drive/layout", "src/emit": "drive/layout"}

# file, what's there, what's put in its place
PLANTED = [
    ("src/io/paths.npk", "if (links > MOST_LINKS)", "if (links > 1000i64)"),
    ("src/io/paths.npk", 'if (to.len > 0i64 && to.ptr[0i64] == 47u8) { done = ""; }', ""),
    ("src/io/paths.npk", 'done = is (up == 0i64) : "" : raw part(done, 0i64, up - 1i64);', 'done = is (up == 0i64) : "" : raw part(done, 0i64, up);'),
    ("src/io/paths.npk", "if (!(raw same_text(raw part(dir, p.from, p.to), raw part(file, q.from, q.to)))) { break; }", "if (p.to != q.to) { break; }"),
    ("src/io/names.npk", "if (path.ptr[i - 1i64] == 47u8) { pass i; }", "if (path.ptr[i - 1i64] == 47u8) { pass i - 1i64; }"),
    ("src/io/bytes.npk", "is (big) : first : second", "is (big) : second : first"),
    ("src/io/bytes.npk", "((n >> 8i64) & 0FF00hexi64)", "((n >> 8i64) & 0FF0000hexi64)"),
    ("src/io/calls.npk", "f.date = raw u64_at(b, 112i64, false);", "f.date = raw u64_at(b, 96i64, false);"),
    ("src/io/calls.npk", '"File exists", "Invalid cross-device link"', '"Invalid cross-device link", "File exists"'),
    ("src/io/source.npk", "&& a.nanoseconds == b.nanoseconds", ""),
    ("src/io/source.npk", "a.device == b.device && a.inode == b.inode && a.size == b.size", "a.device == b.device && a.inode == b.inode"),
    ("src/io/source.npk", "at - s.window.from <= have - len", "at - s.window.from <= have"),
    ("src/io/source.npk", "if (got < len) { pass raw no_bytes(s, id, SRC_TOO_SHORT); }", ""),
    ("src/io/source.npk", "len <= size && at <= size - len", "at + len <= size"),
    ("src/io/text.npk", "at, text);\n    if (o.mem.used >= PIECE) { drop out_flush(o); }", "at, text);\n    if (o.mem.used >= PIECE) { drop region_cut(@o.mem, 0i64); }"),
    ("src/io/text.npk", "if (at + size - i > digits) { b[i] = pad; continue; }", "if (at + size - i >= digits && n > 9i64) { b[i] = pad; continue; }"),
    ("src/io/region.npk", "int64:at = r.used;\n    if (n > r.cap - at)", "int64:at = r.used;\n    if (at > 0i64) { at = at - 1i64; }\n    if (n > r.cap - at)"),
    ("src/read/number.npk", "while (i < until && field.ptr[i] == 32u8)", "while (false)"),
    ("src/read/kind.npk", "if (g.indexes == 2i64)", "if (g.indexes == 1i64)"),
    ("src/read/kind.npk", "drop settle(g, ArchiveKind.Darwin);", "drop settle(g, ArchiveKind.Bsd);"),
    ("src/read/kind.npk", "pass !g.macos && g.aligned && (!g.sure || g.kind == ArchiveKind.Bsd);", "pass !g.macos && g.aligned && !g.sure;"),
    ("src/read/names_gnu.npk", "if (t.ptr[i] == 0u8) { x.by = RowEnd.Zero; }", ""),
    ("src/read/names_gnu.npk", "== 47u8) { x.by = RowEnd.Slash; break; }", "== 47u8) { break; }"),
    ("src/read/names_bsd.npk", "int64:until = raw zero_from(b, l.at, l.at + len);", "int64:until = l.at + len;"),
    ("src/read/head.npk", 'if (front > h.len) { pass raw bad(h, ARC_BAD_HEADER, "its name is longer than the member"); }', ""),
    ("src/read/head.npk", "h.len = h.len - front;", ""),
    ("src/read/head.npk", "(n.value >= 0i64 || at == DATE_AT)", "n.value >= 0i64"),
    ("src/read/head.npk", "|| stored.empty ||", "||"),
    ("src/read/head.npk", "if (thin) { h.inside = g.inside; }", "h.inside = g.inside;"),
    ("src/read/head.npk", "h.mode = raw easy_number(h, text, MODE_AT, MODE_WIDTH, 8i64);", "h.mode = raw easy_number(h, text, MODE_AT, MODE_WIDTH, 10i64);"),
    ("src/read/thin.npk", "|| h.inside > 0i64) { pass NO_NAME; }", ") { pass NO_NAME; }"),
    ("src/read/thin.npk", "    m.len = h.len;\n", ""),
    ("src/read/thin.npk", "if (last >= 0i64 && last != k) { drop src_close(s, a.inner[last].source); }", ""),
    ("src/read/thin.npk", "if (k >= 0i64) { pass k; }", "if (a.inner.count > 0i64) { pass 0i64; }"),
    ("src/read/archive.npk", "h.role != Role.Table && a.index == 0i64", "h.role != Role.Table"),
    ("src/read/archive.npk", "if (size - at >= HEADER_LEN) { pass false; }", ""),
    ("src/objects/elf.npk", "texts.type != SHT_STRTAB || !(raw is_inside(e, texts))", "texts.type != SHT_STRTAB"),
    ("src/objects/elf.npk", "if (t.row != row || !(raw is_inside(e, t)))", "if (t.row != row)"),
    ("src/objects/elf.npk", "pass raw fits(e.sections, e.count, row, len);", "pass true;"),
    ("src/objects/elf.npk", "int64:section = is (e.wide) : 6i64 : 14i64;", "int64:section = is (e.wide) : 6i64 : 12i64;"),
    ("src/objects/elf.npk", "link: raw u32_at(b, at + 8i64 + (4i64 * size), e.big)", "link: raw u32_at(b, at + 40i64, e.big)"),
    ("src/objects/elf.npk", "is (count == 0i64) : zero.len : count", "count"),
    ("src/objects/bit_stream.npk", "int64:to = (s.at + 31i64) & (~31i64);", "int64:to = (s.at + 31i64) & (~7i64);"),
    ("src/objects/bit_stream.npk", "shift = shift + (n - 1i64);", "shift = shift + n;"),
    ("src/objects/bit_stream.npk", "s.at = s.at + (len * 8i64);\n    pass raw align_32(s);", "s.at = s.at + (len * 8i64);\n    pass NIL;"),
    ("src/layout/index.npk", "if (wide && x.form == IndexForm.Usual) { x.len = raw align_up(x.len, 8i64); }", ""),
    ("src/layout/index.npk", "    if (there >= 0i64) { pass there; }\n", ""),
    ("src/layout/index.npk", "x.wide && x.form != IndexForm.Darwin", "false"),
    ("src/layout/index.npk", "{ x.names_len = EMPTY_NAMES; }", "{ }"),
    ("src/layout/second_index.npk", "pass a.ptr[i] < b.ptr[i];", "pass a.ptr[i] > b.ptr[i];"),
    ("src/layout/index.npk", "&& x.symbols.count == 0i64) { x.there = false; }", "&& x.symbols.count == 0i64) { }"),
    ("src/layout/name_places.npk", "if (g >= 0i64) { drop list_push(@p.row, row_of[g]); continue; }", "if (g >= 0i64 && i > 1i64) { drop list_push(@p.row, row_of[g]); continue; }"),
    ("src/layout/places.npk", "y.traits.last_of_all || (s.entries[i].is_object && s.entries[i].symbols > 0i64)", "true"),
    ("src/layout/places.npk", "if (!(raw fits_field(stored, SIZE_WIDTH)))", "if (!(raw fits_field(stored, SIZE_WIDTH + 1i64)))"),
    ("src/layout/places.npk", "int64:at = MAGIC_LEN; // as if", "int64:at = MAGIC_LEN + 4i64; // as if"),
    ("src/layout/traits.npk", "t.names_in_front = true; t.fill = 8i64;", "t.names_in_front = true; t.fill = 2i64;"),
    ("src/emit/writer.npk", "if (y.names.row[i] < at) { continue; }", "if (y.names.row[i] < 0i64) { continue; }"),
    ("src/emit/writer.npk", "if (e.inside > 0i64) { field", "if (false) { field"),
    ("src/emit/writer.npk", "if (!e.ends_in_slash || !y.traits.names_in_table", "if (!y.traits.names_in_table"),
    ("src/emit/commit.npk", "if (was.links > 1i64) { pass false; }", ""),
    ("src/emit/commit.npk", "if (!(raw take_attributes(old_file, d.file))) { pass false; }", ""),
    ("src/emit/commit.npk", "if (refused != 0i64) { pass raw cant_write(s, refused); }", ""),
    ("src/emit/commit.npk", "is (there.i == 0i64) : NEW_MODE : OWN_MODE", "OWN_MODE"),
    ("src/emit/commit.npk", "pass (raw set_mode(d.file, raw mode_after(was.mode))).fault == 0i64;", "pass true;"),
    ("src/emit/commit.npk", "if (d.name.len > 0i64) { discard(raw remove_file(d.name)); }", ""),
    ("src/emit/commit.npk", "if (fault == 0i64) { fault = (raw cut_file(opened.value, size)).fault; }", ""),
    ("src/emit/commit.npk", "if (replace && (raw rename_file(d.name, to)).fault == 0i64) {", "if ((raw rename_file(d.name, to)).fault == 0i64) {"),
    ("src/emit/commit.npk", "while (n < TRIES && fault == EEXIST) decreases TRIES - n {\n        string:name = raw spare_name(dir, n);\n        fault", "while (n < 1i64 && fault == EEXIST) decreases TRIES - n {\n        string:name = raw spare_name(dir, n);\n        fault"),
    ("src/emit/writer.npk", "o.fault = c.write_fault;", ""),
    ("src/emit/header.npk", "DATE_WIDTH - (1i64 + (raw", "DATE_WIDTH - (0i64 + (raw"),
    ("src/objects/bit_stream.npk", "|| words > (s.until - s.at) / 32i64) {", ") {"),
    ("src/objects/bit_stream.npk", "int64:n = number - 4i64;", "int64:n = number - 5i64;"),
    ("src/objects/bitcode.npk", "if ((raw zero_from(b, at, at + x.len)) != at + x.len) { pass false; }", ""),
    ("src/objects/bitcode.npk", "&& linkage != 14i64", ""),
    ("src/objects/bitcode.npk", "r, r.numbers[4i64] != 0i64, 5i64); } // the number", "r, true, 5i64); } // the number"),
    ("src/objects/bitcode.npk", "(m.for_x86_windows && b[at] == 63u8)", "false"),
    ("src/objects/bitcode.npk", "\"llvm.\")) { continue; }", "\"llvm.\")) { }"),
    ("src/objects/bitcode.npk", "pass named && !bits.broken;", "pass !bits.broken;"),
    ("src/objects/bitcode.npk", "else if ((len % 4i64) != 0i64) { pass false; }", "else { }"),
    ("src/objects/bitcode.npk", "x.len > table.blob_len || x.at > table.blob_len - x.len", "false"),
    ("src/objects/assembly.npk", "i = is (t.ptr[i] == 92u8) : i + 2i64 : i + 1i64;", "i = i + 1i64;"),
    ("src/objects/assembly.npk", "if (k.offered[g] && k.defined[g])", "if (k.offered[g])"),
    ("src/objects/assembly.npk", "if (g < 0i64 || !k.offered[g] || !k.defined[g]) { continue; }", "if (g < 0i64 || !k.offered[g]) { continue; }"),
    ("src/objects/assembly.npk", "raw argument(t, at, until, 2i64)", "raw argument(t, at, until, 1i64)"),
    ("src/objects/elf.npk", "&& until < texts.len && texts.ptr[until] == 0u8)", ")"),
    ("src/objects/gcc.npk", "kind != GCC_UNDEFINED && kind != GCC_WEAK_UNDEFINED", "kind != GCC_UNDEFINED"),
    ("src/objects/gcc.npk", "if (kind > GCC_COMMON) { pass false; }", ""),
    ("src/objects/gcc.npk", "if (group == until || until - group <= BEHIND_NAMES) { pass false; }", "if (group == until) { pass false; }"),
    ("src/objects/gcc.npk", "if (to == at || to == until) { pass false; }", "if (to == until) { pass false; }"),
    ("src/objects/elf.npk", "&& (x.flags & SHF_COMPRESSED) == 0i64) { drop list_push(@named, x); }", ") { drop list_push(@named, x); }"),
    ("src/objects/elf.npk", "{ drop offer_others(s, @e, f.table, before); }\n        pass true;\n", "{ drop offer_others(s, @e, f.table, before); }\n"),
    ("src/objects/symbols_of.npk", "while (s.symbols.count > before)", "while (false)"),
    ("src/objects/macho.npk", "(type & N_TYPE) != 0i64 || value != 0i64", "(type & N_TYPE) != 0i64"),
    ("src/objects/macho.npk", "(type & N_STAB) != 0i64", "false"),
    ("src/objects/macho.npk", "bool:big = magic == MH_CIGAM || magic == MH_CIGAM_64;", "bool:big = magic == MH_CIGAM_64;"),
    ("src/objects/macho.npk", "if (!(raw fits(table, count, row, len)) || !(raw fits(names, names_len, 1i64, len))) { pass false; }", ""),
    ("src/objects/macho.npk", "at = at + len_here;", "at = at + 8i64;"),
    ("src/objects/coff.npk", "i = i + 1i64 + records;", "i = i + 1i64;"),
    ("src/objects/coff.npk", "if (section > h.sections && section <", "if (false && section <"),
    ("src/objects/coff.npk", "section != 0i64 || value != 0i64;", "section != 0i64;"),
    ("src/objects/coff.npk", "if (all_weak && class == COFF_WEAK) { pass !has_record || how == COFF_WEAK_ALIAS; }", ""),
    ("src/objects/coff.npk", "int64:until = at + 8i64;", "int64:until = at + 7i64;"),
    ("src/objects/coff.npk", "from = is (place < 4i64) : until : texts + place;", "from = texts + place;"),
    ("src/objects/coff.npk", "if (!data) { drop add_name(s, \"\", plain); }", "drop add_name(s, \"\", plain);"),
    ("src/objects/coff.npk", "if (t.ptr[0i64] == 35u8) { pass raw name_part(s, name, 1i64, t.len - 1i64); }", ""),
    ("src/objects/coff.npk", "if (texts > len - IMPORT_HEADER || ", "if ("),

]


def build(root, name, level, out):
    r = subprocess.run([root / "scripts/build.sh", level, f"tests/{name}.npk", out], cwd=root, capture_output=True, text=True)
    return "" if r.returncode == 0 else f"{name} can't be built at {level}: {(r.stdout + r.stderr)[-900:]}"


def one(root, name, level):
    with tempfile.TemporaryDirectory(prefix="npkar-units-") as folder:
        program = pathlib.Path(folder) / name.split("/")[1]
        failed = build(root, name, level, program)
        if failed:
            return [failed], 0
        wrong, count = DRIVERS[name](program)
        return [f"{level} {line}" for line in wrong], count


def self_test(words):
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "src", "tests/units", "tests/drive", "tests/tools.toml", "scripts"],
                           cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    # As it is now, whatever happens to it in the next minutes
    contents = {name: ((ROOT / name).read_bytes(), (ROOT / name).stat().st_mode & 0o777) for name in names if (ROOT / name).exists()}

    def planted(row):
        name, there, instead = row
        with tempfile.TemporaryDirectory(prefix="npkar-units-") as folder:
            copy = pathlib.Path(folder)
            for file, (data, mode) in contents.items():
                (copy / file).parent.mkdir(parents=True, exist_ok=True)
                (copy / file).write_bytes(data)
                (copy / file).chmod(mode)
            os.symlink(ROOT / ".nitpick", copy / ".nitpick")
            text = (copy / name).read_text()
            if text.count(there) != 1:
                return f"{name} has this {text.count(there)} times: {there!r}"
            (copy / name).write_text(text.replace(there, instead))
            wrong = one(copy, DRIVER_OF[name.rsplit("/", 1)[0]], "-O0")[0]
            if not wrong or "can't be built" in wrong[0]:
                return f"planted in {name}, and not found: {instead!r} {wrong[:1]}"
        return ""

    chosen = [row for row in PLANTED if not words or any(word in row[0] for word in words)]
    with ThreadPoolExecutor(max(2, min(8, (os.cpu_count() or 2)))) as pool:
        missed = [line for line in pool.map(planted, chosen) if line]
    print("\n".join(missed) or f"each of {len(chosen)} planted faults is found")
    return 1 if missed else 0


def main():
    if sys.argv[1:2] == ["--self-test"] and sys.argv[2:]:
        return self_test(sys.argv[2:])
    jobs = [(name, level) for name in DRIVERS for level in LEVELS]
    with ThreadPoolExecutor(len(jobs)) as pool:
        results = list(pool.map(lambda job: one(ROOT, *job), jobs))
    wrong = [line for lines, _ in results for line in lines]
    if wrong:
        print("\n".join(wrong))
        return 1
    print(f"{sum(count for _, count in results)} jobs for {len(DRIVERS)} drivers, each built at -O0 and -O2, as they should be")
    if "--self-test" in sys.argv:
        return self_test([])
    return 0


if __name__ == "__main__":
    sys.exit(main())
