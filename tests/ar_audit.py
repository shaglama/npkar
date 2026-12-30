#!/usr/bin/env python3
"""Reads `ar` archives of every kind and says what's wrong with them: gate `audit` (AT-11, plan doc 04 §3).

It was written from plan doc 01 alone, and from trying GNU ar and llvm-ar, so that a wrong idea in npkar isn't repeated here.
It's strict: an archive has to have exactly the form of the document. What doc 01 §7 lets a reader take is a fault here.

    ar_audit.py ARCHIVE...       prints a line for each fault, and exits 1 if there's one
    ar_audit.py --json ARCHIVE   prints what's in the archive, as an ArchiveListingV1
    ar_audit.py --self-test      tries itself with archives of both reference tools, and with planted faults

As a module: audit(path, files, symbols) gives the faults as (check, offset, text), and listing(path) the ArchiveListingV1. Which symbols
an object has is what llvm-nm says, from the folder that LLVM_BIN names, or else from /usr/lib/llvm-20/bin.
"""
import contextlib
import json
import mmap
import os
import re
import stat
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

show, ignore = lambda name: repr(bytes(name))[1:], lambda *fault: None
LLVM = os.environ.get("LLVM_BIN", "/usr/lib/llvm-20/bin")
HEADER, THIN = 60, b"!<thin>\n"
SORTED = {b"__.SYMDEF SORTED", b"__.SYMDEF_64 SORTED"}       # which neither reference tool writes, but Apple's do
INDEXES, WIDE = {b"/", b"/SYM64/", b"__.SYMDEF", b"__.SYMDEF_64"}, {b"/SYM64/", b"__.SYMDEF_64", b"__.SYMDEF_64 SORTED"}
SPECIAL = INDEXES | SORTED | {b"//", b"/<ECSYMBOLS>/", b"/<HYBRIDMAP>/", b"/<XFGHASHMAP>/"}
# The special members that a kind has, in this order. Each may be missing.
PLACES = {"Gnu": [{b"/", b"/SYM64/"}, {b"//"}], "GnuThin": [{b"/", b"/SYM64/"}, {b"//"}], "Coff": [{b"/", b"/SYM64/"}, {b"/"}, {b"//"}, {b"/<ECSYMBOLS>/"}],
          "Bsd": [{b"__.SYMDEF", b"/SYM64/"}], "Darwin": [{b"__.SYMDEF", b"__.SYMDEF_64"}]}
FIELDS = {"date": (16, 28, rb"0|-?[1-9]\d*"), "owner": (28, 34, rb"0|[1-9]\d*"), "group": (34, 40, rb"0|[1-9]\d*"),
          "mode": (40, 48, rb"0|[1-7][0-7]*")}
MACH_O, BITCODE = {b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe"}, {b"BC\xc0\xde", b"\xde\xc0\x17\x0b"}
COFF = {struct.pack("<H", machine) for machine in (0, 0x14C, 0x8664, 0x1C0, 0x1C2, 0x1C4, 0xAA64, 0xA641, 0xA64E)}


def load(path):
    if not stat.S_ISREG(os.stat(path).st_mode):     # first of all, since to open a named pipe would mean to wait for ever
        raise ValueError("it isn't a file")
    with open(path, "rb") as file:
        # If a mapped file shrinks meanwhile, that kills the whole process. So only what's too big to be read is mapped.
        return file.read() if os.stat(path).st_size < 1 << 28 else mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)


def read_headers(data, say):
    """Walks from header to header, and ends at the first one that doesn't say where the next is."""
    entries, place = [], 8
    while place < len(data):
        raw, left = data[place:place + HEADER], len(data) - place - HEADER
        field, number = raw[:16].rstrip(b" "), re.fullmatch(rb"(0|[1-9]\d*) *", raw[48:58])
        size = int(number[1]) if number else 0
        stored = 0 if data[:8] == THIN and not is_special(field, place) else size
        if left < stored or raw[58:] != b"`\n" or not number:
            say("Headers", place, f"only {len(raw)} bytes are left for a header" if left < 0 else f"{left} bytes are left, but the size is {size}"
                if left < stored else f"the size and the end of the header are {show(raw[48:])}")
            break
        entries.append(SimpleNamespace(place=place, raw=raw, field=field, name=field, size=size, data=data, start=place + HEADER,
                                       length=size, path=None, inside=None, origin=None, slash=False))
        place += HEADER + stored
        if stored % 2:
            if data[place:place + 1] != b"\n":
                say("Headers", place, "no newline fills the odd length")
            # If the newline was left out, the next header begins right here, and the walk can go on with it.
            place += data[place + 58:place + HEADER] != b"`\n"
    return entries


def read_bsd_names(entries, say):
    # The zeros behind a name are counted as if there were no index. That shows only with /SYM64/: others are multiples of 8.
    shift = entries[1].place - 8 if len(entries) > 1 and entries[0].field == b"/SYM64/" else 0
    for entry in entries[1 if shift else 0:]:
        number = re.fullmatch(rb"#1/([1-9]\d*)", entry.field)
        length = int(number[1]) if number else 0
        if not 0 < length <= entry.size:
            say("Names", entry.place, f"{show(entry.field)} is no name of this kind, or longer than the member")
            continue
        entry.name = entry.data[entry.start:entry.start + length].rstrip(b"\0")
        entry.start, entry.length = entry.start + length, entry.length - length
        zeros, right = length - len(entry.name), -(entry.place - shift + HEADER + len(entry.name)) % 8
        if zeros != right:
            say("Kind", entry.place, f"{zeros} zeros are behind the name {show(entry.name)}, not {right}")


def is_special(name, place):
    """Whether this is a special member. An index of the BSDs or macOS is one at the beginning of the archive only."""
    return name in SPECIAL and (place == 8 or not name.startswith(b"__."))


def is_taken_for_something(name):
    """Whether a reader takes this name, with a slash behind it in a header, for something else (doc 01 §2)."""
    return (name + b"/").startswith((b"/", b"#1/", b"__.SYMDEF")) or name == b"ARFILENAMES"


def read_other_names(archive, say):
    """Names of the usual kind, of thin archives and of Windows: they're in the header or in the table of long names."""
    thin, coff, table = archive.kind == "GnuThin", archive.rules == "Coff", archive.table
    row_end, next_row, last_row, rows = b"\0" if coff else b"/\n", 0, None, set()
    for entry in (entry for entry in archive.entries if not is_special(entry.field, entry.place)):
        if not re.match(rb"/\d", entry.field):
            entry.name = entry.field.removesuffix(b"/")
            if thin or entry.name == entry.field or is_taken_for_something(entry.name):
                say("Names", entry.place, f"{show(entry.field)} is no name that this kind has in a header")
            continue
        field = re.sub(rb" +/$", b"", entry.field) if thin and len(entry.field) == 16 else entry.field
        entry.slash = field != entry.field
        reference = re.fullmatch(rb"/(0|[1-9]\d*)(?::([1-9]\d*))?", field)
        row = int(reference[1]) if reference else 0
        end = table.find(row_end, row) if reference and (thin or not reference[2]) else -1
        if end < 0:
            say("Names", entry.place, f"{show(entry.field)} names no row of a table of long names")
            continue
        entry.name, entry.inside = table[row:end], reference[2] and int(reference[2])
        # Doc 01 doesn't say that the rows stand in the order of the members, but both tools write them so. In a thin archive
        # neighbours may share a row. In the kind of Windows all members of one name may: that's how llvm-ar writes them, and with S nothing
        # else tells that kind from the usual one.
        if row != next_row and not (thin and row == last_row) and not (not thin and row in rows):
            say("Names", entry.place, f"the name is in row {row} of the table, but the next one is {next_row}")
        if entry.name[:1] != b"/" and os.path.normpath(entry.name) != entry.name if thin else len(entry.name) < 16 and not is_taken_for_something(entry.name):
            say("Names", entry.place, f"{show(entry.name)} " + ("isn't the short way to the file" if thin else "has room in the header"))
        next_row, last_row = max(next_row, end + len(row_end)), row
        rows.add(row)
    rest, fill = table[next_row:], b"\n" * (next_row % 2)
    if archive.table_at and (rest != fill or not rows):
        unused = len(rest) > 1 or not rows
        say("Names" if unused else "Kind", archive.table_at + next_row,
            f"{show(rest[:40])} is in the table, but no member's name" if unused else f"the table is filled with {show(rest)}, not {show(fill)}")


def follow_thin(archive, say):
    """Finds the files of a thin archive, and the headers of members that are in other archives."""
    others = {}
    for member in archive.members:
        path = member.path = os.path.join(os.path.dirname(archive.path), member.name)
        member.data = None
        if member.inside is None:
            continue
        if path not in others:
            try:
                other = read(path, ignore, nested=True)
                others[path] = {inner.place: inner for inner in other.members if other.kind != "GnuThin"}
            except (OSError, ValueError):
                others[path] = {}
        inner = member.origin = others[path].get(member.inside)
        if not inner and os.path.exists(path):      # An archive that's gone is no fault of this one (doc 01 §5).
            say("Names", member.place, f"no member of {show(member.name)} begins at {member.inside}")
        member.name = inner.name if inner else member.name + b":%d" % member.inside
        if inner and inner.size == member.size:
            member.data, member.start, member.length = inner.data, inner.start, inner.length
    for member in archive.members:  # doc 01 §5: GNU ar leaves the slash of a name of 15 bytes there, but for f. An archive that's gone doesn't tell
        if member.name is not None and (member.inside is None or member.origin) and member.slash and 15 not in (len(member.name), len(member.name.rstrip(b"/").rsplit(b"/", 1)[-1])):
            say("Names", member.place, f"the header of {show(member.name)} has a slash at its end")


def read(path, say, nested=False):
    """The archive as far as it can be read; `say` is told what's wrong with its headers and names."""
    data = load(path)
    if data[:8] not in (b"!<arch>\n", THIN):
        raise ValueError(f"it begins with {show(data[:8])}")
    entries = read_headers(data, say)
    archive = SimpleNamespace(path=os.fsencode(path), data=data, entries=entries, kind="GnuThin" if data[:8] == THIN else "Gnu")
    fields = [entry.field for entry in entries if entry.field != b"/SYM64/"][:2]
    if archive.kind == "Gnu" and fields and fields[0].startswith((b"#1/", b"__.SYMDEF")):
        read_bsd_names(entries, say)
        # Somebody may have put objects of macOS into an archive of the BSDs. In one of macOS all contents begin and end at a multiple of 8.
        aligned = all((entry.start | entry.length) % 8 == 0 for entry in entries if entry.field.startswith(b"#1/") and not (entry is entries[0] and entry.name in SPECIAL))
        macos = entries[0].name.startswith(b"__.SYMDEF_64") or aligned and any(data[entry.start:entry.start + 4] in MACH_O for entry in entries)
        archive.rules = archive.kind = "Darwin" if macos else "Bsd"
    else:
        of_windows = fields == [b"/", b"/"] or any(entry.field == b"/<ECSYMBOLS>/" for entry in entries)
        archive.kind = "Coff" if archive.kind == "Gnu" and of_windows else archive.kind
        table = next((entry for entry in entries if entry.field == b"//"), None)
        archive.table_at, archive.table = (table.start, data[table.start:table.start + table.size]) if table else (None, b"")
        # What `llvm-ar --format=coff` writes with S or 64 bits is of the usual kind by doc 01 §7. Only the ends of the rows tell.
        archive.rules = "Coff" if archive.kind == "Gnu" and b"\0" in archive.table and b"/\n" not in archive.table else archive.kind
        read_other_names(archive, say)
    for entry in entries:  # a name in the table of long names is a member's, whatever it looks like
        entry.special = is_special(entry.field, entry.place) or archive.kind in ("Bsd", "Darwin") and entry.name.startswith(b"__.") and is_special(entry.name, entry.place)
    archive.members = [entry for entry in entries if not entry.special]
    archive.numbers = {member.place: number for number, member in enumerate(archive.members)}
    archive.index = entries[0] if entries and entries[0].special and entries[0].name in INDEXES | SORTED else None
    if archive.kind == "GnuThin" and not nested:
        follow_thin(archive, say)
    return archive


def read_index(index, say):
    """The pairs (place of a header, name) in an index, as far as it can be read."""
    body, width = index.data[index.start:index.start + index.length], 8 if index.name in WIDE else 4
    bad = lambda at, text: say("Index", index.start + at, text)
    if index.name.startswith(b"/"):
        count = int.from_bytes(body[:width], "big")
        names_at = width * (count + 1)
        if names_at > len(body):
            bad(0, f"{count} symbols are more than {len(body)} bytes can hold")
            return []
        *names, fill = body[names_at:].split(b"\0", count)
        used = len(body) - len(fill)
        # Doc 01 §3 says nothing else, but GNU ar fills an index of 64 bits up to a multiple of 8. llvm-ar makes it even. Both are taken.
        if len(names) < count or fill not in (bytes(used % 2), bytes(-used % 8 if width == 8 else used % 2)):
            bad(used, f"{count} symbols have {len(names)} names, and behind them is {show(fill[:20])}")
        return list(zip(struct.unpack(f">{count}{'Q' if width == 8 else 'I'}", body[width:names_at]), names))
    pairs_length = int.from_bytes(body[:width], "little")
    names_at, pairs, next_name = 2 * width + pairs_length, [], 0
    names_length = int.from_bytes(body[names_at - width:names_at], "little")
    fill_at = names_at + names_length
    if pairs_length % (2 * width) or fill_at > len(body):
        bad(0, f"pairs of {pairs_length} bytes and names of {names_length} don't fit into {len(body)}")
        return []
    numbers = struct.unpack(f"<{pairs_length // width}{'Q' if width == 8 else 'I'}", body[width:names_at - width])
    for at, place in zip(numbers[::2], numbers[1::2]):
        end = body.find(b"\0", names_at + at, fill_at)
        if at != next_name and index.name not in SORTED or end < 0:
            bad(names_at, f"the name of symbol {len(pairs)} is at {at}, not at {next_name}, or has no end")
            return pairs
        pairs.append((place, body[names_at + at:end]))
        next_name = end + 1 - names_at
    if next_name != names_length and index.name not in SORTED and (pairs or body[names_at:fill_at] != bytes(3)):
        bad(names_at + next_name, "there are names without a symbol")
    if body[fill_at:] != bytes(-(index.start + fill_at) % 8):
        bad(fill_at, f"{show(body[fill_at:][:20])} is behind the names, which doesn't fill them to a multiple of 8")
    return pairs


def find_symbols(archive):
    """What one run of llvm-nm finds in the members that are objects: {number: (whose code it is, [(type, name), ...])}.
    It's None if that can't be known, and then nothing that the index says of the member is a fault: for GCC's code, whose own list, which
    llvm-nm doesn't read, decides (doc 03 §4), for bitcode that's too new, and for a file of a thin archive that's gone or was changed."""
    found, asked = {}, {}
    with tempfile.TemporaryDirectory(prefix="ar_audit.") as folder:
        for number, member in enumerate(archive.members):
            data, start, length = member.data, member.start, member.length
            if data is None and not member.inside:
                with contextlib.suppress(OSError, ValueError):
                    data, start = load(member.path), 0
            gone = data is None or member.data is None and len(data) != length
            magic, has = b"" if gone else data[start:start + min(4, length)], lambda text: data.find(text, start, start + length) >= 0
            if gone or magic == b"\x7fELF" and has(b".gnu.lto_"):
                found[number] = None
            elif magic in MACH_O | BITCODE | {b"\x7fELF"} or length >= 20 and magic[:2] in COFF:
                asked[number] = "LLVM" if magic in BITCODE or has(b".llvm.lto") else "Windows" if magic[:2] in COFF else "any"
                Path(folder, str(number)).write_bytes(data[start:start + length])
        if not asked:
            return found
        Path(folder, "all").write_text("\n".join(map(str, asked)))
        # --special-syms: names like $d of ARM are in the index too, if they're global.
        done = subprocess.run([os.path.join(LLVM, "llvm-nm"), "-A", "-p", "-g", "-U", "--special-syms", "--no-demangle", "@all"],
                              cwd=folder, capture_output=True)
    if done.returncode < 0:
        return found | dict.fromkeys(asked)
    failed, symbols = {int(number) for number in re.findall(rb"error: (\d+): ", done.stderr)}, []
    # What begins like an object but can't be read is a file (doc 03 §1).
    found |= {number: None if number in failed else (whose, []) for number, whose in asked.items() if number not in failed or whose == "LLVM"}
    for line in done.stdout.split(b"\n")[:-1]:
        parts = re.fullmatch(rb"(\d+): (?:[0-9a-f]+|-+) (\S) (.*)", line, re.DOTALL)
        if parts:
            symbols = (found.get(int(parts[1])) or (None, []))[1]
            symbols.append(parts.groups()[1:])
        elif symbols:       # the rest of a name with a newline in it
            symbols[-1] = symbols[-1][0], symbols[-1][1] + b"\n" + line
    return found


def read_third(entry, say):
    """The pairs (number of a member from 1, name) in the index that Windows has for ARM64EC, whose names are sorted."""
    body = entry.data[entry.start:entry.start + entry.length]
    count = int.from_bytes(body[:4], "little")
    if 4 + 2 * count > len(body):
        say("Index", entry.start, f"{count} symbols are more than {len(body)} bytes can hold")
        return []
    *names, fill = body[4 + 2 * count:].split(b"\0", count)
    if len(names) < count or fill not in (b"", b"\0") or len(body) % 2:
        say("Index", entry.start, f"{count} symbols have {len(names)} names, and behind them is {show(fill[:20])}")
    if names != sorted(set(names)):
        say("Index", entry.start, "the names of the third index aren't sorted, or twice there")
    return list(zip(struct.unpack_from(f"<{count}H", body, 4), names))


def is_for_both(name):
    return name.startswith(b"__IMPORT_DESCRIPTOR_") or name == b"__NULL_IMPORT_DESCRIPTOR" or name[:1] == b"\x7f" and name.endswith(b"_NULL_THUNK_DATA")


def machine_of(member):
    """The processor of an object of Windows, or 0 if it's another file."""
    head = member.data[member.start:member.start + min(8, member.length)]
    if head[:4] == b"\0\0\xff\xff" and len(head) == 8:  # with many sections, or of an import library
        return int.from_bytes(head[6:8], "little")
    return int.from_bytes(head[:2], "little") if head[:2] in COFF else 0


def check_third(archive, found, say):
    """The third index of Windows: beside code for ARM64, it has the names of all other code. Gives the numbers of the members with such code."""
    entry = next((entry for entry in archive.entries if entry.name == b"/<ECSYMBOLS>/" and entry.special), None)
    machines = {number: machine_of(archive.members[number]) for number in found}
    foreign = {number for number, machine in machines.items() if machine not in (0, 0xAA64)}
    if any(found[number] and found[number][0] == "LLVM" for number in found):
        foreign = None  # only LLVM knows for whom its own code is
    elif not any(machine in (0xAA64, 0xA641, 0xA64E) for machine in machines.values()):
        foreign = set()
    pairs = read_third(entry, say) if entry else []
    if foreign is None:
        return None
    seen, wanted = set(), set()
    for number in sorted(foreign):
        for _, name in (found[number] or (None, []))[1]:
            if not is_for_both(name) and name not in seen:
                seen.add(name)
                wanted.add((number + 1, name))
    if {pair for pair in pairs if not is_for_both(pair[1])} != wanted:
        say("Index", entry.place if entry else -1, f"the third index isn't right: look at {sorted({pair for pair in pairs if not is_for_both(pair[1])} ^ wanted)[:3]}")
    return foreign


def check_symbols(archive, rules, pairs, found, say):
    listed, seen = {}, set()
    foreign = check_third(archive, found, say) if rules == "Coff" else set()
    for place, name in pairs:
        listed.setdefault(archive.numbers.get(place), []).append(name)
    if not found and rules in ("Gnu", "GnuThin", "Bsd"):
        say("Index", archive.index.place, "there's an index, but no member is an object")
    for number, member in enumerate(archive.members):
        names, (whose, symbols) = listed.get(number, []), found.get(number, ("any", [])) or (None, [])
        expected = [name for _, name in symbols] if number not in (foreign or ()) else []
        if foreign is None:
            whose = "LLVM"
        if rules == "Coff":
            expected = [name for name in dict.fromkeys(expected) if name not in seen]
        right = whose is None or names == expected
        if whose == "LLVM":
            # Names from assembly may be missing (doc 03 §5), and llvm-ar goes by the machine code, if any. So only extra names are faults.
            right = set(names) <= {name for _, name in symbols}
        elif archive.index.name in SORTED:
            right = whose is None or sorted(names) == sorted(expected)
        elif whose == "Windows" and rules != "Coff":
            # Weak externals without a section: GNU ar leaves them out and llvm-ar doesn't. Both are taken, for all or none.
            right = right or names == [name for kind, name in symbols if kind != b"W"]
        if not right:
            wrong = sorted(set(names) ^ set(expected))
            say("Index", member.place, f"the index isn't right for {show(member.name)}: look at " + (show(wrong[0]) if wrong else "the order"))
        seen.update(names)


def check_headers(archive, rules, say):
    slots = PLACES[rules]
    for entry in archive.entries:
        for what, (at, end, form) in FIELDS.items():
            form = b"" if entry.field == b"//" else b"0" if entry.special and entry.name in INDEXES and what != "date" else form
            if not re.fullmatch(rb"(?:%b) *" % form, entry.raw[at:end]):
                say("Headers", entry.place + at, f"the {what} of {show(entry.name)} is {show(entry.raw[at:end])}")
        if (not entry.name or b"\0" in entry.name) and entry.inside is None:  # what a member is called in another archive is no fault of this one
            say("Names", entry.place, f"the name is {show(entry.name)}")
        slot = next((slot for slot, names in enumerate(slots) if entry.special and entry.name in names), len(slots))
        if entry.special and slot == len(slots):
            say("Names", entry.place, f"a special member {show(entry.name)} doesn't belong here")
        slots = slots[slot + 1:] if entry.special else []
        if rules == "Darwin" and (entry.start + entry.length) % 8:
            say("Kind", entry.place, f"{show(entry.name)} doesn't end at a multiple of 8")


def check_index(archive, rules, say):
    """The form of the index and its places, and the second index of Windows. Gives the pairs back."""
    pairs, index, numbers = read_index(archive.index, say), archive.index, archive.numbers
    order = [numbers.get(place, -1) for place, _ in pairs]
    if -1 in order:
        say("Index", index.place, f"symbol {order.index(-1)} is at {pairs[order.index(-1)][0]}, where no member's header is")
    elif index.name in SORTED:
        if [name for _, name in pairs] != sorted(name for _, name in pairs):
            say("Index", index.place, "the names aren't sorted, though the index says so")
    elif order != sorted(order):
        say("Index", index.place, "the symbols aren't in the order of the members")
    if rules != "Coff":
        return pairs
    if len({name for _, name in pairs}) < len(pairs):
        say("Index", index.place, "a name is in the index twice")
    second = next((entry for entry in archive.entries[1:2] if entry.name == b"/"), None)
    if second and len(numbers) <= 0xFFFF and max(numbers, default=0) <= 0xFFFFFFFF:
        # Everything in it follows from the first index, so what it has to be can be made and compared.
        names = sorted((name, number + 1) for number, (_, name) in zip(order, pairs))
        right = struct.pack(f"<{len(numbers) + 2}I{len(names)}H", len(numbers), *numbers, len(names), *(number for _, number in names))
        right += b"".join(name + b"\0" for name, _ in names)
        right += bytes(len(right) % 2)
        body = archive.data[second.start:second.start + second.length]
        if body != right:
            say("Index", second.start + len(os.path.commonprefix([body, right])), "from here on the second index doesn't agree with the first")
    elif second or index.name == b"/":      # Doc 01 §6.3 doesn't say what goes with 64 bits. llvm-ar writes no second index then.
        say("Kind", index.place, "there's too much in the archive for a second index" if second else "the second index is missing")
    return pairs


def check_files(archive, rules, files, say):
    if len(files) != len(archive.members):
        say("Contents", -1, f"there are {len(archive.members)} members, not {len(files)}")
    for member, (name, contents) in zip(archive.members, files):
        if os.fsencode(name) not in (member.name, member.path):
            say("Names", member.place, f"the name is {show(member.name)}, not {show(os.fsencode(name))}")
        contents += b"\n" * (-len(contents) % 8 if rules == "Darwin" else 0)
        # The file of a thin archive may have changed or gone since then, so only the size in the header is compared.
        if member.data[member.start:member.start + member.length] != contents if member.data else member.size != len(contents):
            say("Contents", member.place, f"{show(member.name)} hasn't the contents of the file that went in")


def audit(path, files=None, symbols=True):
    """The faults as (check, offset, text). `files` are the (name, bytes) that the members have to be, in order.
    What an archive can't tell isn't a fault: that it has no index (`S`), or one of 64 bits that needn't be (SYM64_THRESHOLD)."""
    faults, results = [], []
    try:
        archive = read(path, lambda *fault: faults.append(fault))
    except (OSError, ValueError) as error:
        return [("Kind", -1, f"this is no archive: {error}")]
    found = find_symbols(archive) if symbols and archive.index else None
    # The BSDs' kind and that of macOS can look alike (doc 01 §7), so such an archive is held against both, and what fits better counts.
    for rules in dict.fromkeys([archive.rules, "Bsd", "Darwin"]) if archive.rules in ("Bsd", "Darwin") else [archive.rules]:
        results.append([])
        say = lambda *fault: results[-1].append(fault)
        check_headers(archive, rules, say)
        pairs = check_index(archive, rules, say) if archive.index else []
        if rules == "Coff" and not archive.index:
            for entry in archive.entries:
                if entry.special and entry.name == b"/<ECSYMBOLS>/":
                    read_third(entry, say)
        if found is not None:
            check_symbols(archive, rules, pairs, found, say)
        if files is not None:
            check_files(archive, rules, files, say)
    return sorted(faults + min(results, key=len), key=lambda fault: fault[1])


def listing(path):
    """The ArchiveListingV1 of an archive. A field that's no number is 0, as doc 01 §7 has it."""
    archive, members, text = read(path, ignore), [], lambda name: name.decode("utf-8", "surrogateescape")
    for member in archive.members:
        source = member.origin or member        # The fields of a member in another archive are those of its header there (doc 01 §5).
        date, owner, group, mode = (re.fullmatch(rb" *(%b) *" % form, source.raw[at:end]) for (at, end, _), form in
                                    zip(FIELDS.values(), (rb"-?\d+", rb"\d+", rb"\d+", rb"[0-7]+")))
        members.append({"name": text(member.name), "header": member.place, "size": source.length, "mode": f"{int(mode[1], 8):o}" if mode else "0",
                        "date": int(date[1]) if date else 0, "owner": int(owner[1]) if owner else 0, "group": int(group[1]) if group else 0})
        members[-1] |= {"path": text(member.path)} if member.path else {"contents": member.start}
        members[-1] |= {"inside": member.inside} if member.inside else {}
    index = archive.index and {"bits": 64 if archive.index.name in WIDE else 32, "symbols": [
        {"name": text(name), "member": archive.numbers[place]} for place, name in read_index(archive.index, ignore) if place in archive.numbers]}
    third = next((entry for entry in archive.entries if entry.special and entry.name == b"/<ECSYMBOLS>/"), None)
    if index and third:
        index["ecSymbols"] = [{"name": text(name), "member": number - 1} for number, name in read_third(third, ignore) if 0 < number <= len(members)]
    return {"archive": os.fsdecode(path), "kind": archive.kind, "size": len(archive.data), "members": members, "index": index}


SOURCES = {
    "a.c": """static int own; int data1 = 1, common1; __attribute__((weak)) int weak1(void) { return own; } extern int other;
              __attribute__((visibility("hidden"))) int hidden1(void) { return 2; } int foo(void) { return other; }""",
    "an_object_with_a_long_name.c": "int foo(void) { return 3; } int bars = 4;", "n.c": "extern int nothing;",
    "odd.txt": "x", "even.txt": "xy", "a_text_with_a_long_name.txt": "hello"}
MIXED = ["odd.txt", "a.o", "an_object_with_a_long_name.o", "even.txt", "a_text_with_a_long_name.txt"]
SETS = {"mixed": MIXED, "texts": MIXED[::4], "equal": MIXED[:2] * 2, "bare": ["n.o", "even.txt"], "none": []}
BSD_NAME = re.compile(rb"#1/12(?=.{35}644)")
# The check that has to find it, an archive, and what's changed there: the first such bytes, a pattern or a place, and the new bytes.
# In "mixed" the table of long names has its header at 142 and odd.txt at 262.
FAULTS = [
    ("Headers", "mixed", [(48, b"6"), (158, b"0"), (278, b"x"), (278, b" 0"), (290, b" "), (296, b"-1"), (302, b"648"), (302, b"0644"),
                          (310, b"a"), (310, b" 1"), (321, b"\r"), (323, b"\0"), (b"`\nx\n", b"`\nx"), (b"hello\n", b"hello"), (b"hello\n", b"hel"),
                          (b"hello\n", b"hello\n\n"), (b"644     5 ", b"644     99"), (b"644     5 ", b"644     3 ")]),
    ("Names", "mixed", [(15, b"/"), (269, b" "), (263, b"\0"), (b"/0   ", b"/3   "), (b"/0   ", b"/99  "), (b"/0   ", b"/0  /"), (b"/0   ", b"/0:8 "),
                        (b"even.txt/", b"evil.txt/"), (b"even.txt/   ", b"__.SYMDEF/  "), (b"even.txt/", b"//       ")]),
    ("Names", "texts", [(b"a_long_name.txt", b"a/\nong_name.txt")]), ("Names", "long", [(b"/30 ", b"/0  ")]),
    ("Names", "thin mixed", [(b"/0   ", b"odd/ "), (b"elf/odd", b"elf//dd")]), ("Names", "nested", [(b"/0:262", b"/0:264")]),
    ("Names", "bsd mixed", [(BSD_NAME, b"#1/99"), (BSD_NAME, b"odd.t")]), ("Names", "windows", [(b"name.o\0", b"name.o/")]),
    ("Index", "mixed", [(68, b"\xff"), (71, b"\6"), (75, b"\xff"), (re.compile(rb"^(.{72})....(.{16})(....)", re.DOTALL), rb"\1\3\2\3"),
                        (re.compile(rb"^(.{88})....(....)", re.DOTALL), rb"\1\2\2"), (b"weak1\0", b"weak2\0"),
                        (b"data1\0common1", b"common1\0data1"), (b"bars\0\0", b"bars\0x")]),
    ("Index", "bare", [(b"\x7fELF", b"\x7fELG")]), ("Index", "gnu 64", [(75, b"\6")]), ("Index", "darwin 64", [(103, b"\1")]),
    ("Index", "bsd mixed", [(80, b"\x39"), (88, b"\1"), (92, b"\7"), (140, b"\x28"), (b"bars\0\0", b"bars\0x")]),
    ("Index", "windows", [(b"bars\0common1\0", b"common1\0bars\0"), (re.compile(rb"..(?=bars\0common1)", re.DOTALL), b"\1\0"),
                          (b"`\n\5\0\0\0", b"`\n\4\0\0\0")]),
    ("Contents", "mixed", [(b"hello", b"hellp"), (b"`\nxy", b"`\nyx"), (b"GCC: (", b"GCC; (")]),
    ("Contents", "thin mixed", [(b"644     1 ", b"644     2 ")]), ("Contents", "macos", [(b"x\n\n\n\n\n\n\n", b"x\n\n\n\n\n\n ")]),
    ("Kind", "mixed", [(b"!<arch>\n", b"!<arcx>\n"), (b"60        `", b"59        `"), (b".txt/\n\n", b".txt/\n ")]),
    ("Kind", "bsd mixed", [(BSD_NAME, b"#1/11")]), ("Kind", "macos", [(b"644     20 ", b"644     19 ")]),
    ("Kind", "windows", [(b".txt\0\n", b".txt\0\0"), (re.compile(rb"(?<=bars\0.)/ {15}0.*?(?=// )", re.DOTALL), b"")])]


def make_archives(folder):
    """Archives of both reference tools as {name: (path, [(name, bytes)])}, of objects of Linux, macOS and Windows."""
    environment, archives, kinds = os.environ | {"PATH": LLVM + ":" + os.environ["PATH"]}, {}, ("gnu", "bsd", "darwin", "coff")
    for system, compiler in (("elf", "gcc"), ("mac", "clang -target x86_64-apple-macos13"), ("win", "clang -target x86_64-pc-windows-msvc")):
        Path(folder, system).mkdir()
        for name, text in SOURCES.items():
            Path(folder, system, name).write_text(text)
        command = [*compiler.split(), "-fcommon", "-c", *(name for name in SOURCES if name.endswith(".c"))]
        subprocess.run(command, cwd=Path(folder, system), env=environment, check=True)
    plans = [(prefix + name, "ar qc" + flag, "elf", members) for name, members in SETS.items() for prefix, flag in (("", ""), ("thin ", "T"))]
    # For an object without symbols llvm-ar makes an index of 8 bytes in the usual kind, where GNU ar and doc 01 §2 have 4.
    plans += [(f"{kind} {name}", f"llvm-ar --format={kind} qc", "elf", members) for name, members in SETS.items() for kind in kinds
              if (kind, name) != ("gnu", "bare")]
    plans += [(f"{kind} {flag or 64}", f"llvm-ar --format={kind} qc{flag}", "elf", MIXED) for kind in kinds for flag in ("S", "U", "")]
    plans += [("S", "ar qcS", "elf", MIXED), ("U", "ar qcU", "elf", MIXED), ("long", "ar qc", "elf", MIXED[2:3] * 2),
              ("thin S", "ar qcTS", "elf", MIXED), ("thin llvm", "llvm-ar qcT", "elf", MIXED), ("nested", "ar qcT", "elf", ["../mixed.a", "a.o"]),
              ("macos", "llvm-ar qc", "mac", MIXED[1:] + MIXED[:1]), ("windows", "llvm-ar --format=coff qc", "win", MIXED),
              ("windows gnu", "ar qc", "win", MIXED), ("coff long", "llvm-ar --format=coff qc", "elf", MIXED[2:0:-1] + MIXED[2:3])]
    for name, tool, system, members in plans:
        # The archive's path isn't one from the root, since GNU ar stores wrong ways to the files of a thin archive then.
        subprocess.run([*tool.split(), f"../{name}.a", *members], cwd=Path(folder, system), check=True,
                       env=environment | ({"SYM64_THRESHOLD": "1"} if name.endswith("64") else {}))
        files = [(f"{system}/{member}" if "T" in tool else member, Path(folder, system, member).read_bytes()) for member in members]
        archives[name] = Path(folder, name + ".a"), archives["mixed"][1] + files[1:] if name == "nested" else files
    return archives


def self_test():
    wrong, planted = [], [(check, name, *change) for check, name, changes in FAULTS for change in changes]
    with tempfile.TemporaryDirectory(prefix="ar_audit.") as folder:
        archives, damaged = make_archives(folder), Path(folder, "damaged.a")
        for name, (path, files) in archives.items():
            wrong += [f"{name}: a fault that isn't there: {fault}" for fault in audit(path, files)]
        for check, name, old, new in planted:
            good, files = archives[name][0].read_bytes(), archives[name][1]
            bad = (good[:old] + new + good[old + len(new):] if isinstance(old, int) else
                   good.replace(old, new, 1) if isinstance(old, bytes) else old.sub(new, good, count=1))
            damaged.write_bytes(bad)
            faults = audit(damaged, files)
            if bad == good or check not in {fault[0] for fault in faults}:
                wrong.append(f"{name}: {check} doesn't find {old} -> {new}, but there's {faults}")
    print("\n".join(wrong) or f"{len(archives)} archives of the reference tools are right, and each of {len(planted)} planted faults is found")
    return 1 if wrong else 0


def main(arguments):
    sys.stdout.reconfigure(errors="backslashreplace")
    if arguments == ["--self-test"]:
        return self_test()
    if len(arguments) == 2 and arguments[0] == "--json":
        try:
            return print(json.dumps(listing(arguments[1]), indent=1))
        except (OSError, ValueError) as error:
            sys.exit(f"{arguments[1]}: this is no archive: {error}")
    if not arguments or arguments[0].startswith("-"):
        sys.exit(__doc__)
    faults = [f"{path}: {check} at {offset}: {text}\n" for path in arguments for check, offset, text in audit(path)]
    sys.stdout.writelines(faults)
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
