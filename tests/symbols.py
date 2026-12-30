#!/usr/bin/env python3
"""Gate `symbols` (AT-14, plan doc 04 §7): npkar finds in objects what the reference archivers put into an index.

    symbols.py [--random N] [--keep]

GCC, Clang and NASM compile a few sources for all systems that npkar knows, with and without link-time optimization, and tests/objects.py
makes N random objects of each format, 1,000 if it isn't said. The reference tool makes one archive of each group: GNU ar where it can read
the objects, else llvm-ar. tests/ar_audit.py reads its index, and tests/drive/symbols.npk has to find the same names in each member,
in the same order.

LLVM's code may have assembly in it, as text, and functions whose names say how they're called. Random ones are compared with what llvm-nm finds, in any
order, since that's LLVM's own affair.
"""
import argparse
import concurrent.futures
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/units")]
import ar_audit  # noqa: E402
import assembly_texts  # noqa: E402
import run as units  # noqa: E402

LLVM = pathlib.Path(os.environ.get("LLVM_BIN", "/usr/lib/llvm-20/bin"))
CLANG = str(LLVM / "clang")
GNU = ["ar", "rc"]
LLVM_AR = [str(LLVM / "llvm-ar"), "--format=gnu", "-rc"]
LLVM_AR_WINDOWS = [str(LLVM / "llvm-ar"), "--format=coff", "-rc"]

SOURCES = {
    "a.c": """int f(void) { return 1; } int common; extern int u; static int s = 2; int g(void) { return u + s; }
__attribute__((weak)) int w; __attribute__((weak)) int wf(void) { return 2; } extern __attribute__((weak)) int wu; int h(void) { return wu; }
const char *str = "x"; __thread int tl; int a_rather_long_name_for_a_function(int x) { return x; }""",
    "b.cc": """template<class T> T twice(T x) { return x + x; } struct A { virtual ~A(); int v; virtual int m(); }; A::~A() {} int A::m() { return twice(v); }
inline int inl() { static int k; return ++k; } int use() { return inl() + twice(3); } namespace n { int x = 1; static int y; }
extern "C" int c_name() { return n::x + n::y; } inline int iv = 3; int *piv() { return &iv; } namespace { int an() { return 4; } } int ua() { return an(); }""",
    # What only ELF has
    "e.c": """int real(void) { return 1; } int ali(void) __attribute__((alias("real"))); static int hid(void) { return 2; }
extern int wali(void) __attribute__((weak, alias("hid"))); static int (*res(void))(void) { return hid; } int ifu(void) __attribute__((ifunc("res")));
__attribute__((visibility("hidden"))) int hidden; __attribute__((visibility("protected"))) int protect = 1; extern const int ce; int use(void) { return ce; }
__attribute__((section("mine"))) int here = 5; int renamed(void) __asm__("other$name"); int renamed(void) { return 3; } inline int gi(void) { return 9; } int call(void) { return gi(); }
extern inline __attribute__((gnu_inline)) int egi(void) { return 8; } int call2(void) { return egi(); }
asm(".globl from_asm\\nfrom_asm: nop"); __asm__(".symver real,real@@V1");""",
    # What only Windows has
    "w.c": """int __stdcall sc(int a, int b) { return a + b; } int __fastcall fc(int a, int b, int c) { return a + b + c; } int __cdecl cc(int a) { return a; }
__declspec(dllexport) int de(void) { return 1; } __declspec(dllimport) int di(void); int us(void) { return di(); }""",
    "n.asm": """global foo, a_long_name_for_nasm
extern bar
section .text
foo: nop
a_long_name_for_nasm: nop
loc: nop
section .data
x: dd 0
common cc 4
global absol
absol equ 5
""",
    "d.def": "LIBRARY some.dll\nEXPORTS\nfunc\ndat DATA\nconstant CONSTANT\nrenamed=other\n_std@8\nord @5\nnon @6 NONAME\n",
}
WINDOWS = ["x86_64-pc-windows-msvc", "i686-pc-windows-msvc", "x86_64-w64-windows-gnu"]  # and what GNU ar can't read:
WINDOWS_ARM = ["aarch64-pc-windows-msvc", "arm64ec-pc-windows-msvc", "thumbv7-pc-windows-msvc"]
MACOS = ["x86_64-apple-macos11", "arm64-apple-macos11", "i386-apple-macos10.13", "arm64_32-apple-watchos7", "armv7k-apple-watchos4"]
LINUX = ["x86_64", "i686", "aarch64", "riscv64", "powerpc64", "powerpc64le", "mips", "s390x", "arm"]


def compilations():
    """(group, name of the object, command) for each."""
    plain = ["-O0", "-O2", "-O1 -g", "-Os -ffunction-sections -fdata-sections -fcommon"]
    for system in LINUX:
        for source in ("a.c", "b.cc", "e.c"):
            for how in plain:
                if source != "e.c" or system in ("x86_64", "i686", "aarch64"):  # not every machine has ifuncs
                    yield "ELF", f"{system}-{source}{how}", [CLANG, "-target", f"{system}-linux-gnu", *how.split(), source]
    for systems, group in ((WINDOWS, "Windows"), (WINDOWS_ARM, "Windows on ARM"), (MACOS, "macOS")):
        for system in systems:
            for source in ("a.c", "b.cc", *(["w.c"] if "windows" in system else [])):
                for how in plain:
                    yield group, f"{system}-{source}{how}", [CLANG, "-target", system, *how.split(), source]
    for system, group in ((LINUX[0], "LLVM's code"), (LINUX[1], "LLVM's code"), (LINUX[2], "LLVM's code"), (MACOS[0], "LLVM's code elsewhere"),
                          (MACOS[2], "LLVM's code elsewhere"), (WINDOWS[0], "LLVM's code elsewhere"), (WINDOWS[1], "LLVM's code elsewhere")):
        for source in ("a.c", "b.cc", *(["w.c"] if "windows" in system else ["e.c"] if "apple" not in system else [])):
            for how in ("-O0 -flto", "-O2 -flto", "-O2 -flto=thin", "-O2 -flto=thin -fsplit-lto-unit", "-O2 -flto -fsplit-lto-unit -fwhole-program-vtables",
                        *(["-O1 -flto -ffat-lto-objects"] if "code elsewhere" not in group else [])):
                target = system if "-" in system else f"{system}-linux-gnu"
                yield group, f"{system}-{source}{how}", [CLANG, "-target", target, *how.split(), source]
    for source in ("a.c", "b.cc", "e.c"):
        for how in ("-O0", "-O2", "-O3", "-O0 -fcommon", "-O2 -ffat-lto-objects", "-O2 -ffunction-sections -fdata-sections", "-O1 -gz=zstd -g",
                    "-O1 -g -Wa,--compress-debug-sections=zlib", "-O2 -m32", "-O2 -flto-partition=none", "-O1 -flto-compression-level=0"):
            yield "GCC's code", f"gcc-{source}{how}", ["g++" if source == "b.cc" else "gcc", "-flto", *how.split(), source]
    for form, group in (("elf64", "ELF"), ("elf32", "ELF"), ("elfx32", "ELF"), ("win64", "Windows"), ("win32", "Windows"), ("macho64", "macOS"), ("macho32", "macOS")):
        yield group, f"nasm-{form}", ["nasm", "-f", form, "n.asm"]


def compile_all(folder):
    """{group: [names of objects]}, and what couldn't be made."""
    for name, text in SOURCES.items():
        (folder / name).write_text(text)
    made, wrong = {}, []

    def one(job):
        group, name, command = job
        name = name.replace(" ", "").replace("=", "") + ".o"
        options = [] if command[0] == "nasm" else ["-c", "-w"]
        r = subprocess.run([*command, *options, "-o", name], cwd=folder, capture_output=True, text=True)
        return group, name, r.stderr if r.returncode else ""

    with concurrent.futures.ThreadPoolExecutor(max(2, min(8, os.cpu_count() or 2))) as pool:
        for group, name, error in pool.map(one, compilations()):
            if error:
                wrong.append(f"{name} can't be compiled: {error[:200]}")
            else:
                made.setdefault(group, []).append(name)
    for machine in ("i386:x86-64", "i386", "arm64", "arm64ec", "arm"):
        subprocess.run([LLVM / "llvm-dlltool", "-m", machine, "-d", "d.def", "-l", "imports.lib"], cwd=folder, check=True)
        library = ar_audit.listing(folder / "imports.lib")
        data = (folder / "imports.lib").read_bytes()
        for i, m in enumerate(library["members"]):
            name = f"import-{machine.replace(':', '-')}-{i}.o"
            (folder / name).write_bytes(data[m["contents"]:m["contents"] + m["size"]])
            made.setdefault("import libraries", []).append(name)
    subprocess.run(["ld", "-r", "-o", "two-lists.o", *[n for n in made.get("GCC's code", []) if "-O0.o" in n][:2]], cwd=folder, check=True, capture_output=True)
    made["GCC's code"].append("two-lists.o")
    return made, wrong


def make_random(folder, count):
    """Random objects of each format, of machines and with names that the reference tool can read."""
    dice, made = random.Random(2026), {}
    # Without what the reference tools don't take: symbols of a type or in a section that there isn't, or without a name, and two old forms of ARM
    for kind, make in (("ELF", lambda dice: units.random_elf(dice, types=(0, 1, 2, 3, 5, 6, 10))), ("Windows", lambda dice: units.random_coff(dice, sections=(0, 0, 1, 1, -1, -2), names=("foo", "exactly8", "longer_than_8"), records=(0,), machines=(0x14C, 0x8664, 0x1C4, 0xAA64))),
                       ("macOS", units.random_macho), ("import libraries", units.random_import)):
        for i in range(count):
            name = f"random-{kind.split()[0]}{i}.o"
            (folder / name).write_bytes(make(dice)[0])
            made.setdefault(kind, []).append(name)
    return made


def index_of(folder, tool, names):
    """{name: its symbols, in order} by the index of an archive that the reference tool makes, or None for what isn't in it."""
    (folder / "ref.a").unlink(missing_ok=True)
    (folder / "words").write_text("\n".join(names))
    r = subprocess.run([*tool, "ref.a", "@words"], cwd=folder, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{tool[0]}: {r.stderr[-400:]}")
    listing = ar_audit.listing(folder / "ref.a")
    found = {m["name"]: [] for m in listing["members"]}
    for symbol in (listing["index"] or {"symbols": []})["symbols"]:
        found[listing["members"][symbol["member"]]["name"]].append(symbol["name"])
    return found


def found_by_npkar(folder, driver, names, weak_too):
    r = subprocess.run([driver, *(["+"] if weak_too else []), *names], cwd=folder, capture_output=True, text=True, errors="surrogateescape")
    if r.returncode:
        raise RuntimeError(f"the driver ends with {r.returncode}")
    found, name = {}, None
    for line in r.stdout.splitlines():
        if line.startswith(". "):
            found[name].append(bytes.fromhex(line[2:]).decode("utf-8", "surrogateescape"))
        else:
            name = line.rsplit(": ", 1)[0]
            found[name] = []
    return found


def compare(folder, driver, what, tool, names):
    """Lines about the objects in which npkar finds something else. llvm-ar lists weak symbols of Windows that are elsewhere, also in an archive of
    the usual kind, where npkar goes by GNU ar."""
    want, got = index_of(folder, tool, names), found_by_npkar(folder, driver, names, "Windows" in what and tool != GNU)
    if tool == LLVM_AR_WINDOWS:  # a name is in such an index once, for its first member
        seen = set()
        for name in names:
            got[name] = [s for s in dict.fromkeys(got[name]) if s not in seen]
            seen.update(got[name])
    wrong = [f"{what}: {name}: npkar finds {got.get(name)}, and {pathlib.Path(tool[0]).name} has {want.get(name)}" for name in names if got.get(name) != want.get(name)]
    return wrong


def compare_assembly(folder, driver, count):
    """How many texts the assembler takes, and lines about those in which npkar finds other names. A quarter more has functions that are called in odd ways."""
    dice, texts = random.Random(2027), {}
    for i in range(count):
        target = dice.choice(list(assembly_texts.TARGETS))
        texts[f"assembly{i}.o"] = assembly_texts.module_with(target, assembly_texts.random_text(dice, target))
    for i in range(count // 4):
        texts[f"functions{i}.o"] = assembly_texts.module_of_functions(dice, 25)

    def names_in(name):  # one at a time, since llvm-nm may end at the first text with a mistake in it
        subprocess.run([LLVM / "llvm-as", "-o", name], cwd=folder, input=texts[name].encode(), check=True)
        r = subprocess.run([LLVM / "llvm-nm", "--defined-only", "--extern-only", "--format=posix", name], cwd=folder, capture_output=True, text=True)
        return None if r.returncode or "error: " in r.stderr else sorted(line.rsplit(" ", 3)[0] for line in r.stdout.splitlines())
    with concurrent.futures.ThreadPoolExecutor(max(2, min(8, os.cpu_count() or 2))) as pool:
        want = {name: found for name, found in zip(texts, pool.map(names_in, texts)) if found is not None}
    got = found_by_npkar(folder, driver, list(want), False)
    return len(want), [f"assembly: {texts[name]}: npkar finds {sorted(set(got[name]) - set(want[name]))}, and llvm-nm {sorted(set(want[name]) - set(got[name]))}" for name in want if sorted(got[name]) != want[name]]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--random", type=int, default=1000, metavar="N")
    parser.add_argument("--keep", action="store_true", help="keep the objects")
    a = parser.parse_args()
    folder = pathlib.Path(tempfile.mkdtemp(prefix="npkar-symbols-"))
    r = subprocess.run([ROOT / "scripts/build.sh", "-O2", "tests/drive/symbols.npk", folder / "driver"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"tests/drive/symbols.npk can't be built: {(r.stdout + r.stderr)[-900:]}")
    driver = folder / "driver"
    made, wrong = compile_all(folder)
    count = 0
    for group, names in made.items():
        elsewhere = group in ("Windows on ARM", "macOS", "LLVM's code elsewhere", "import libraries")
        wrong += compare(folder, driver, group, LLVM_AR if elsewhere else GNU, names)
        count += len(names)
        for system in [*WINDOWS, *WINDOWS_ARM] if "Windows" in group else []:
            # Each processor alone, and not ARM64EC: llvm-ar has an index of its own for that, /<ECSYMBOLS>/, and for others among ARM64
            some = [name for name in names if name.startswith(system) and "arm64ec" not in name]
            wrong += compare(folder, driver, f"{group}, in an archive of its kind", LLVM_AR_WINDOWS, some) if some else []
    for group, names in make_random(folder, a.random).items():
        wrong += compare(folder, driver, f"random {group}", GNU if group == "ELF" else LLVM_AR, names)
        count += len(names)
    read, other = compare_assembly(folder, driver, a.random)
    wrong += other
    if read < a.random / 3:
        wrong.append(f"assembly: only {read} of {a.random} modules are any use")
    if a.keep:
        print(f"kept {folder}")
    else:
        shutil.rmtree(folder)
    shown = {}
    for line in wrong:  # some of each group
        shown.setdefault(line.split(":")[0], []).append(line)
    print("\n".join(line[:900] for lines in shown.values() for line in lines[:3]))
    print(f"{count} objects of {len(made)} groups and {4 * a.random} random ones among them, and {read} random modules: npkar finds other names than the reference in {len(wrong)}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
