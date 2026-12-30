# Changes

Versions are numbered as [semver.org](https://semver.org) has it. What counts is the command line, what goes to standard output, exit codes, the codes of messages, the JSON, and the bytes of archives.

## 0.1.0 (2026-12-30)

The first version.

- `ar` and `ranlib` in one program, which does what GNU `ar` 2.46 does: `r`, `q`, `d`, `m`, `t`, `p`, `x` and `s` with all modifiers, files of words, scripts for `-M`, and thin archives. The archives have the same bytes.
- Archives of the BSDs, macOS and Windows with `--format`, with the bytes that `llvm-ar` 20.1.8 writes, the index for ARM64EC included.
- An index of ELF, COFF and Mach-O objects for any processor, of import libraries, and of GCC's and LLVM's own code for link-time optimization, without plugins.
- An archive is replaced in one step. Several npkars at one archive take turns.
- Damaged archives, output that can't be written and unknown options are errors. [DIFFERENCES.md](docs/DIFFERENCES.md) lists everything that GNU `ar` does otherwise.
- `t --json` lists an archive for other programs, `--check` finds what's wrong with one, and `--json-diag` writes messages as JSON. Each message has a code.
- A library of 10,000 objects takes a fifth of a second and 8 MB.

Before that there were two tags on the way: `v0.0.4`, when npkar could take the place of `ar` and `ranlib` in ordinary builds, and `v0.0.5`, when it had all kinds of archives and scripts.
