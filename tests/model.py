"""What archives look like, byte for byte: the tests' own writer.

It shares no code with npkar and was written from doc 01 of the plan. The cases compare what a
tool wrote with what these functions give. That GNU ar and llvm-ar write the same is a case too,
so the model can't be wrong without anybody noticing.
"""
import struct
from dataclasses import dataclass

MAGIC, THIN = b"!<arch>\n", b"!<thin>\n"


@dataclass
class Member:
    name: str
    data: bytes = b""
    symbols: list = None  # of an object, the names in its index, in order; None if it's no object
    date: int = 0
    uid: int = 0
    gid: int = 0
    mode: int = 0o644
    inside: int = 0  # in a thin archive: where in the archive `name` the member is
    called: str = ""  # and its name there
    machine: int = 0  # of an object of Windows: its processor, if that matters

    def raw_name(self):
        return self.name.encode("utf-8", "surrogateescape")


def header(name, size, date=0, uid=0, gid=0, mode=0o644):
    """The 60 bytes in front of a member. A number that's None leaves its field empty."""
    text = lambda n, form="d": b"" if n is None else format(n, form).encode()
    name = name if isinstance(name, bytes) else name.encode()
    head = (name.ljust(16) + text(date).ljust(12) + text(uid).ljust(6) + text(gid).ljust(6)
            + text(mode, "o").ljust(8) + text(size).ljust(10) + b"`\n")
    assert len(head) == 60, head
    return head


def padded(data, to=2, by=b"\n"):
    return data + by * (-len(data) % to)


def names_of(members):
    return [(name, i) for i, m in enumerate(members) for name in m.symbols or []]


def in_header(name):
    """Whether a name stands in the header, and not in the table of long names: it's short, and nobody takes it for something else."""
    return 0 < len(name) < 16 and not (name + b"/").startswith((b"/", b"#1/", b"__.SYMDEF")) and name != b"ARFILENAMES"


def has_index(members):
    return any(m.symbols is not None for m in members)


def gnu(members, index=True, thin=False, date=0, wide=False):
    """The kind that Linux uses. `wide` is the index with 64-bit numbers."""
    table, fields, last = b"", [], None
    for m in members:
        name = m.raw_name()
        if not thin and in_header(name):
            fields.append(name + b"/")
            continue
        if not thin or name != last:  # GNU ar lets neighbours share a row in thin archives only
            at, table, last = len(table), table + name + b"/\n", name
        field = b"/%d" % at + (b":%d" % m.inside if m.inside else b"")
        # GNU ar leaves the slash that a name of 15 bytes would have in an ordinary archive
        fields.append(field.ljust(15) + b"/" if thin and len((m.called.encode() or name).rsplit(b"/", 1)[-1]) == 15 and len(field) < 16 else field)
    front = header("//", len(padded(table)), None, None, None, None) + padded(table) if table else b""
    symbols = names_of(members)
    size, form = (8, ">Q") if wide else (4, ">I")
    texts = b"".join(name.encode() + b"\0" for name, _ in symbols)
    length = size * (1 + len(symbols)) + len(texts)
    length += -length % (8 if wide else 2)  # GNU ar fills a wide one to a multiple of 8
    at = 8 + len(front) + (60 + length if index and has_index(members) else 0)
    places, bodies = [], bytearray()
    for m, name in zip(members, fields):
        places.append(at + len(bodies))
        bodies += header(name, len(m.data), m.date, m.uid, m.gid, m.mode) + (b"" if thin else padded(m.data))
    out = THIN if thin else MAGIC
    if index and has_index(members):
        body = struct.pack(form, len(symbols)) + b"".join(struct.pack(form, places[i]) for _, i in symbols) + texts
        out += header("/SYM64/" if wide else "/", length, date, 0, 0, 0) + body.ljust(length, b"\0")
    return out + front + bodies


LIKE_INDEX = {"__.SYMDEF", "__.SYMDEF SORTED", "__.SYMDEF_64", "__.SYMDEF_64 SORTED"}  # the first member of the BSDs' kinds is one if it's called so


def bsd(members, index=True, darwin=False, date=0, wide=False, by_name=False):
    """The kind of the BSDs, and that of macOS, which aligns the members to 8 bytes as well. With `by_name` the index is sorted, as Apple's tools
    write it: the pairs are, and the names stay where they are."""
    symbols = names_of(members)
    texts = b"".join(name.encode() + b"\0" for name, _ in symbols) or (b"\0" * 3 if has_index(members) else b"")
    size, form = (8, "<Q") if wide else (4, "<I")
    front = 0
    called = b"__.SYMDEF" + b"_64" * wide + b" SORTED" * by_name
    called = called.ljust(20 if by_name else 12, b"\0")
    usual = wide and not darwin  # llvm-ar gives the BSDs the usual index when it needs 64 bits
    if index and (has_index(members) or darwin or members and members[0].name in LIKE_INDEX):
        front = 60 + len(called) + size + 2 * size * len(symbols) + size + len(texts)
        front += -(8 + front) % 8
        if usual:
            front = 60 + size * (1 + len(symbols)) + len(texts)
            front += front % 2
    places, bodies = [], bytearray()
    for m in members:
        at = 8 + front + len(bodies)
        places.append(at)
        name = m.raw_name()
        # The contents begin at a multiple of 8, counted without the index. That's the same place, unless the index is the usual one.
        name += b"\0" * (-(8 + len(bodies) + 60 + len(name)) % 8)
        data = padded(m.data, 8) if darwin else m.data
        bodies += header(b"#1/%d" % len(name), len(name) + len(data), m.date, m.uid, m.gid, m.mode) + padded(name + data)
    out = MAGIC
    if front and usual:
        body = struct.pack(">Q", len(symbols)) + b"".join(struct.pack(">Q", places[i]) for _, i in symbols) + texts
        out += header("/SYM64/", front - 60, date, 0, 0, 0) + body.ljust(front - 60, b"\0")
    elif front:
        body, at, pairs = called + struct.pack(form, 2 * size * len(symbols)), 0, []
        for name, i in symbols:
            pairs.append((name, struct.pack(form, at) + struct.pack(form, places[i])))
            at += len(name.encode()) + 1
        body += b"".join(pair for _, pair in (sorted(pairs, key=lambda p: p[0]) if by_name else pairs))
        body += struct.pack(form, len(texts)) + texts
        out += header(b"#1/%d" % len(called), front - 60, date, 0, 0, 0) + body.ljust(front - 60, b"\0")
    return out + bodies


ARM64, ARM64EC, ARM64X = 0xAA64, 0xA641, 0xA64E


def is_for_both(name):
    """Whether a name says which DLL is needed, which is for ARM64's own programs and for others."""
    return name.startswith("__IMPORT_DESCRIPTOR_") or name == "__NULL_IMPORT_DESCRIPTOR" or name.startswith("\x7f") and name.endswith("_NULL_THUNK_DATA")


def coff(members, index=True, date=0, wide=False):
    """The kind of Windows: two indexes, of which the second one is sorted, and long names that end in 0, each once. With 64 bits
    there's only the usual index, and without any the archive is of the usual kind. If there's code for ARM64 beside other code, the other's names
    are in a third index, behind the table of long names."""
    row_end = b"\0" if index else b"/\n"
    machines = [m.machine for m in members if m.symbols is not None]
    has_third = index and any(machine in (ARM64, ARM64EC, ARM64X) for machine in machines) and any(machine not in (0, ARM64) for machine in machines)
    others = {i for i, m in enumerate(members) if has_third and m.machine not in (0, ARM64)}
    table, fields, rows = b"", [], {}
    for m in members:
        name = m.raw_name()
        if not in_header(name) and name not in rows:
            rows[name] = len(table)
            table += name + row_end
        fields.append(name + b"/" if in_header(name) else b"/%d" % rows[name])
    long = header("//", len(padded(table)), None, None, None, None) + padded(table) if table else b""
    first_of, third_of = {}, {}
    for name, i in names_of(members):
        if i in others:
            third_of.setdefault(name, i)
        elif name not in first_of:
            first_of[name] = i  # a name is in these indexes once
            if has_third and members[i].machine and is_for_both(name):
                third_of[name] = i  # and here even if another one had it first
    index = index and (not wide or bool(first_of))  # that of 64 bits is there only if there's a symbol
    third = b""
    if third_of:
        rows = sorted((name.encode(), i + 1) for name, i in third_of.items())
        third = struct.pack("<I", len(rows)) + b"".join(struct.pack("<H", i) for _, i in rows) + b"".join(name + b"\0" for name, _ in rows)
        third = padded(third, by=b"\0")
        long += header("/<ECSYMBOLS>/", len(third), date, 0, 0, 0) + third
    symbols = list(first_of.items())
    even = lambda n: n + n % 2
    texts = b"".join(name.encode() + b"\0" for name, _ in symbols)
    first = even(4 + 4 * len(symbols) + len(texts))
    second = even(8 + 4 * len(members) + 2 * len(symbols) + len(texts))
    if wide:
        first = even(8 + 8 * len(symbols) + len(texts))
    at = 8 + ((60 + first + (0 if wide else 60 + second)) if index else 0) + len(long)
    places, bodies = [], bytearray()
    for m, name in zip(members, fields):
        places.append(at + len(bodies))
        bodies += header(name, len(m.data), m.date, m.uid, m.gid, m.mode) + padded(m.data)
    if not index:
        return MAGIC + long + bodies
    if wide:
        one = struct.pack(">Q", len(symbols)) + b"".join(struct.pack(">Q", places[i]) for _, i in symbols) + texts
        return MAGIC + header("/SYM64/", first, date, 0, 0, 0) + one.ljust(first, b"\0") + long + bodies
    one = struct.pack(">I", len(symbols)) + b"".join(struct.pack(">I", places[i]) for _, i in symbols) + texts
    by_name = sorted(symbols, key=lambda s: s[0].encode())
    two = (struct.pack("<I", len(members)) + b"".join(struct.pack("<I", p) for p in places) + struct.pack("<I", len(symbols))
           + b"".join(struct.pack("<H", i + 1) for _, i in by_name) + b"".join(name.encode() + b"\0" for name, _ in by_name))
    return (MAGIC + header("/", first, date, 0, 0, 0) + one.ljust(first, b"\0")
            + header("/", second, date, 0, 0, 0) + two.ljust(second, b"\0") + long + bodies)
