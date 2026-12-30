"""Small objects with chosen symbols, made without a compiler, so that their bytes never change.

A symbol is a name, or a tuple of its name and what's special about it (see each function).
"""
import struct

LOCAL, GLOBAL, WEAK, UNIQUE = 0, 1, 2, 10
UNDEF, ABS, COMMON, XINDEX = 0, 0xFFF1, 0xFFF2, 0xFFFF
DEFAULT, INTERNAL, HIDDEN, PROTECTED = 0, 1, 2, 3
EM_386, EM_PPC64, EM_X86_64, EM_AARCH64 = 3, 21, 62, 183


def elf(*symbols, bits=64, order="<", machine=EM_X86_64, extra=b"", table=True, kind=1, headers=True, extended=False, more=()):
    """An ELF object. A symbol: (name, binding=GLOBAL, section=1, visibility=DEFAULT, type=0).
    `extra` stands in .text, and without `table` there's no symbol table. `kind` is 1 for an object, 2 for a
    program. Without `headers` there are no sections at all, as in some programs; with `extended` their number
    stands where it goes when it doesn't fit into 16 bits. `more` are other sections: (name, type, flags, contents)."""
    rows = [(s,) if isinstance(s, str) else s for s in symbols]
    rows = [(*r, *(GLOBAL, 1, DEFAULT, 0)[len(r) - 1:]) for r in rows]
    rows.sort(key=lambda r: r[1] != LOCAL)
    wide = bits == 64
    strtab, entries = bytearray(b"\0"), [bytes(24 if wide else 16)]
    for name, binding, section, visibility, sort in rows:
        at, info = len(strtab), binding << 4 | sort
        strtab += name.encode() + b"\0"
        entries.append(struct.pack(order + "IBBHQQ", at, info, visibility, section, 0, 0) if wide else
                       struct.pack(order + "IIIBBH", at, 0, 0, info, visibility, section))
    symtab = b"".join(entries)
    names = b"\0.text\0.symtab\0.strtab\0.shstrtab\0"
    more_at = []
    for name, *_ in more:
        more_at.append(len(names))
        names += name.encode() + b"\0"
    text = (b"\xc3" + extra).ljust(8, b"\0")
    start = 64 if wide else 52
    parts, places = b"", []
    for part in (text, symtab, strtab, names, *[contents for *_, contents in more]):
        parts += b"\0" * (-len(parts) % 8)
        places.append((start + len(parts), len(part)))
        parts += part
    parts += b"\0" * (-len(parts) % 8)
    first_global = 1 + sum(r[1] == LOCAL for r in rows)
    entry = len(entries[0])
    section = lambda name, kind, flags, place, link=0, info=0, align=1, size=0: struct.pack(
        order + ("IIQQQQIIQQ" if wide else "IIIIIIIIII"), name, kind, flags, 0, *place, link, info, align, size)
    names_in = 4 if table else 2
    count = names_in + 1 + len(more)
    sections = [section(0, 0, 0, (0, count if extended else 0), names_in if extended else 0, align=0), section(1, 1, 6, places[0], align=8)]
    if table:
        sections += [section(7, 2, 0, places[1], 3, first_global, 8, entry), section(15, 3, 0, places[2])]
    sections.append(section(23, 3, 0, places[3]))
    sections += [section(at, sort, flags, place) for (_, sort, flags, _), at, place in zip(more, more_at, places[4:])]
    ident = b"\x7fELF" + bytes([2 if wide else 1, 1 if order == "<" else 2, 1]) + bytes(9)
    head = ident + struct.pack(order + ("HHIQQQIHHHHHH" if wide else "HHIIIIIHHHHHH"), kind, machine, 1, 0, 0, start + len(parts) if headers else 0, 0,
                               start, 0, 0, 64 if wide else 40, 0 if extended or not headers else count, 0xFFFF if extended else names_in)
    return head + parts + b"".join(sections)


def gcc_list(*symbols, part="0123456789abcdef"):
    """The section in which GCC's own code lists its symbols, for `more` of elf(). A symbol: (name, kind=0, group=""). The kinds are 0
    defined, 1 weak, 2 undefined, 3 weak and undefined, 4 common."""
    rows = [(s,) if isinstance(s, str) else s for s in symbols]
    rows = [(*r, *(0, "")[len(r) - 1:]) for r in rows]
    return ".gnu.lto_.symtab." + part, 1, 0x80000000, b"".join(
        name.encode() + b"\0" + group.encode() + b"\0" + bytes([kind, i % 4]) + struct.pack("<QI", i * 8, i) for i, (name, kind, group) in enumerate(rows))


BIGOBJ_CLASS = bytes.fromhex("c7a1bad1eebaa94baf20faf66aa4dcb8")


def coff(*symbols, machine=0x8664, big=False):
    """A Windows object. A symbol: (name, storage class=2, section=1, value=0, records=0). Class 2 is global, 3 is
    static, 105 is weak; an undefined symbol has the section 0, and with a value it's a common one. So many
    `records` that say more about it stand behind it; the first one of a weak symbol says that it's another name (3). `big` is the form for many sections (/bigobj)."""
    rows = [(s,) if isinstance(s, str) else s for s in symbols]
    rows = [(*r, *(2, 1, 0, 0)[len(r) - 1:]) for r in rows]
    strings, table = bytearray(), bytearray()
    for name, storage, section, value, records in rows:
        name = name.encode()
        short = name.ljust(8, b"\0") if len(name) <= 8 else struct.pack("<II", 0, 4 + len(strings))
        strings += b"" if len(name) <= 8 else name + b"\0"
        table += short + struct.pack("<IiHBB" if big else "<IhHBB", value, section, 0, storage, records)
        more = (struct.pack("<II", 0, 3) if storage == 105 else b"\1\2\3\4more").ljust(20 if big else 18, b"\7")
        table += more * records
    text = b"\xc3\0\0\0"
    count, start = len(table) // (20 if big else 18), 56 if big else 20
    head = struct.pack("<HHIIIHH", machine, 1, 0, start + 40 + len(text), count, 0, 0)
    if big:
        head = struct.pack("<HHHHI16sIIIIIII", 0, 0xFFFF, 2, machine, 0, BIGOBJ_CLASS, 0, 0, 0, 0, 1, start + 40 + len(text), count)
    section = struct.pack("<8sIIIIIIHHI", b".text", 0, 0, len(text), start + 40, 0, 0, 0, 0, 0x60500020)
    return head + section + text + table + struct.pack("<I", 4 + len(strings)) + strings


def coff_with_more(one, front=b"", wide=True):
    """A Windows object of one section with an optional header, as `ld -r` writes it. With `front` it's a program."""
    magic, size = (0x20B, 240) if wide else (0x10B, 224)
    more = struct.pack("<H", magic) + bytes(size - 2)
    by = len(front) + len(more)
    table, contents = struct.unpack_from("<I", one, 8)[0], struct.unpack_from("<I", one, 40)[0]
    head = one[:8] + struct.pack("<I", table + by) + one[12:16] + struct.pack("<H", size) + one[18:20]
    return front + head + more + one[20:40] + struct.pack("<I", contents + by) + one[44:]


def windows_program(one, wide=True):
    """A program that has the symbols of this object."""
    return coff_with_more(one, (b"MZ" + bytes(58) + struct.pack("<I", 128)).ljust(128, b"\0") + b"PE\0\0", wide)


def coff_import(name, library="some.dll", data=False, machine=0x8664, kind=1):
    """The short form of a member of an import library: `name` of a DLL, as code or as data. `kind` says how the
    DLL calls it: 1 as it stands, 2 without what's in front, 3 without what's behind the @ either."""
    texts = name.encode() + b"\0" + library.encode() + b"\0"
    return struct.pack("<HHHHIIHH", 0, 0xFFFF, 0, machine, 0, len(texts), 0, (1 if data else 0) | kind << 2) + texts


def macho(*symbols, bits=64, order="<"):
    """An object of macOS. A symbol: (name, type=0x0f, section=1, value=0). 0x0f is external and in a
    section, 0x01 external and undefined (with a value, common), 0x0e local, 0x1f private external."""
    rows = [(s,) if isinstance(s, str) else s for s in symbols]
    rows = [(*r, *(0x0F, 1, 0)[len(r) - 1:]) for r in rows]
    wide = bits == 64
    strings, table = bytearray(b"\0"), bytearray()
    for name, kind, section, value in rows:
        table += struct.pack(order + ("IBBHQ" if wide else "IBBHI"), len(strings), kind, section, 0, value)
        strings += name.encode() + b"\0"
    text = b"\xc3" + bytes(7)
    segment, sect = (72, 80) if wide else (56, 68)
    start = (32 if wide else 28) + segment + sect + 24
    head = struct.pack(order + "IIIIIII", 0xFEEDFACF if wide else 0xFEEDFACE, 0x01000007 if wide else 7, 3, 1, 2, segment + sect + 24, 0)
    head += bytes(4) if wide else b""
    head += struct.pack(order + "II16s" + ("QQQQ" if wide else "IIII") + "IIII", 0x19 if wide else 1, segment + sect, b"",
                        0, len(text), start, len(text), 7, 7, 1, 0)
    head += struct.pack(order + "16s16s" + ("QQ" if wide else "II") + "IIIIIII" + ("I" if wide else ""), b"__text", b"__TEXT",
                        0, len(text), start, 0, 0, 0, 0x80000000, 0, 0, *([0] if wide else []))
    head += struct.pack(order + "IIIIII", 2, 24, start + len(text), len(rows), start + len(text) + len(table), len(strings))
    return head + text + table + strings


class Bits:
    """Writes LLVM's stream of bits: llvm.org/docs/BitCodeFormat.html."""

    def __init__(self):
        self.value, self.count = 0, 0
        self.words = bytearray()

    def fixed(self, value, width):
        self.value |= value << self.count
        self.count += width
        while self.count >= 32:
            self.words += struct.pack("<I", self.value & 0xFFFFFFFF)
            self.value >>= 32
            self.count -= 32

    def varied(self, value, width):
        while value >> (width - 1):
            self.fixed(value & ((1 << (width - 1)) - 1) | 1 << (width - 1), width)
            value >>= width - 1
        self.fixed(value, width)

    def align(self):
        self.fixed(0, -self.count % 32)

    def block(self, number, contents, outer=2, width=4):
        """A block: `contents` writes what's in it."""
        self.fixed(1, outer)
        self.varied(number, 8)
        self.varied(width, 4)
        self.align()
        at = len(self.words)
        self.words += bytes(4)
        contents()
        self.fixed(0, width)
        self.align()
        self.words[at:at + 4] = struct.pack("<I", (len(self.words) - at - 4) // 4)

    def record(self, code, numbers, width=4):
        self.fixed(3, width)
        self.varied(code, 6)
        self.varied(len(numbers), 6)
        for number in numbers:
            self.varied(number, 6)

    def form(self, *operands, width=4):
        """DEFINE_ABBREV. An operand: a number that's always the same, or (coding,) or (coding, value). Codings: 1 fixed, 2 varied, 3 array,
        4 six bits for a letter, 5 bytes."""
        self.fixed(2, width)
        self.varied(len(operands), 5)
        for operand in operands:
            if isinstance(operand, int):
                self.fixed(1, 1)
                self.varied(operand, 8)
                continue
            self.fixed(0, 1)
            self.fixed(operand[0], 3)
            if operand[0] <= 2:
                self.varied(operand[1], 5)


FUNCTION, VARIABLE, ALIAS, IFUNC = 8, 7, 14, 18
INTERNAL_LINKAGE, PRIVATE_LINKAGE, AVAILABLE_ELSEWHERE = 3, 9, 12


def bitcode(*modules, wrapper=False, forms=False, version=2, short=0, away=0):
    """LLVM's own code. A module: (symbols, layout of data, assembly). A symbol: (name, record=FUNCTION, linkage=0, defined=True).
    With `forms` records have forms of their own instead of the plain one. The table of names is `short` of so many bytes, or the
    names are said to stand so many bytes further on (`away`)."""
    bits, table = Bits(), bytearray()
    bits.words += b"BC\xc0\xde"
    bits.block(13, lambda: bits.record(1, list(b"LLVM20.1.8"), width=5), width=5)

    def module(symbols, layout, assembly):
        bits.record(1, [version])
        if forms:
            bits.form(3, (3,), (1, 8))                                    # 4: the layout, a letter in 8 bits
            bits.form(8, (2, 8), (1, 10), 7, (1, 0), (1, 1), (2, 4), (3,), (2, 6))   # 5: a function
            bits.fixed(4, 4)
            bits.varied(len(layout), 6)
            for letter in layout.encode():
                bits.fixed(letter, 8)
            bits.form(99, (5,))                                           # 6: three bytes, which don't fill a word
            bits.fixed(6, 4)
            bits.varied(3, 6)
            bits.align()
            bits.fixed(0x434241, 24)
            bits.align()
        else:
            bits.record(3, list(layout.encode()))
        bits.block(17, lambda: bits.record(1, [3, 4]), outer=4)           # one that's to be skipped
        if assembly:
            bits.record(4, list(assembly.encode()))
        for name, record, linkage, defined in symbols:
            at, size = len(table) + away, len(name.encode())
            table.extend(name.encode())
            if record == FUNCTION and forms:
                bits.fixed(5, 4)
                bits.varied(at, 8)
                bits.fixed(size, 10)
                bits.fixed(int(not defined), 1)
                bits.varied(linkage, 4)
                bits.varied(2, 6)
                bits.varied(0, 6)
                bits.varied(1234, 6)
            elif record == FUNCTION:
                bits.record(record, [at, size, 1, 0, int(not defined), linkage, 0, 0])
            elif record == VARIABLE:
                bits.record(record, [at, size, 1, 3, int(defined) * 5, linkage, 0])
            else:
                bits.record(record, [at, size, 1, 0, 1, linkage, 0])

    def strings():
        del table[len(table) - short:]
        if forms:
            bits.form(1, (5,))
            bits.fixed(4, 4)
        else:
            bits.form((1, 3), (5,))
            bits.fixed(4, 4)
            bits.fixed(1, 3)
        bits.varied(len(table), 6)
        bits.align()
        for byte in table:
            bits.fixed(byte, 8)
        bits.align()

    for symbols, layout, assembly in modules:
        rows = [(s,) if isinstance(s, str) else s for s in symbols]
        rows = [(*r, *(FUNCTION, 0, True)[len(r) - 1:]) for r in rows]
        bits.block(8, lambda: module(rows, layout, assembly))
    bits.block(23, strings)
    data = bytes(bits.words)  # with whole words, as every block has
    return struct.pack("<IIIII", 0x0B17C0DE, 0, 20, len(data), 7) + data + bytes(8) if wrapper else data
