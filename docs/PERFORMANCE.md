# Performance

npkar makes a library of 10,000 objects in a quarter of a second, and changes one of its members in less than a tenth. That's close to what `llvm-ar` takes, with a tenth of its memory. GNU `ar` takes 40 seconds for the first and 2.5 for the second.

## Results

10,000 objects of 1 KB, with three symbols each:

| | npkar | llvm-ar | GNU ar |
| :--- | ---: | ---: | ---: |
| make it, `rc` | 0.227 s, 8 MB | 0.161 s, 79 MB | 40.669 s, 193 MB |
| list it, `t` | 0.016 s, 2 MB | 0.031 s, 72 MB | 0.099 s, 88 MB |
| replace one, `r` | 0.068 s, 8 MB | 0.071 s, 79 MB | 2.525 s, 151 MB |
| replace all, `r` | 0.242 s, 9 MB | 0.188 s, 90 MB | 35.017 s, 278 MB |
| delete one, `d` | 0.074 s, 8 MB | 0.076 s, 79 MB | 2.555 s, 151 MB |
| make the index, `s` | 0.067 s, 8 MB | 0.027 s, 63 MB | 2.708 s, 151 MB |
| extract all, `x` | 0.505 s, 2 MB | 0.552 s, 72 MB | 0.579 s, 88 MB |
| list it as JSON, `t --json` | 0.046 s, 4 MB | | |
| check it, `--check` | 0.069 s, 5 MB | | |

- **100,000 members** take npkar ten times as long: 2.4 s and 75 MB to make the library, 0.17 s and 14 MB to list it. GNU `ar`'s time grows with the square of the number of members, so few notice below a thousand: `rc` of 1,000 objects takes it 0.3 s, of 4,000 already 4 s.
- **A member of 2 GB** takes less than 1 MB of memory. The kernel copies it, for which it needs 2.4 s here, and npkar's own time doesn't show.

These are seconds of the processor, for the program and for the kernel's work on its behalf, and the most memory that was in use. Each is the least of two rounds, in which the tools took turns. They were measured in December 2026 on a virtual machine with 16 processors of a Xeon Gold 6146 at 3.2 GHz, with Linux Mint 27, `llvm-ar` 20.1.8 and GNU `ar` 2.46. Other programs kept the machine busy, which is why the clock on the wall isn't in the table. The files were in the page cache.

To measure on another machine:

```bash
python3 tests/speed.py --table      # some ten minutes, nearly all of them for GNU ar
```

Without `--table` that's the gate `speed`: it asks whether npkar keeps the limits of [the plan](../roadmap/plan/04-VERIFICATION-ORACLES-AND-TARGET-LADDER.md#7-real-work), and takes a minute.

## Where the time goes

Most of it is the kernel's. For `rc`, each file is opened twice, once for its symbols and once for its contents: so npkar never has more than three files open, however many there are, and it needs no memory for contents. `llvm-ar` maps all files at once, which costs it memory instead of calls.

What keeps the rest small:

- **Members are found by name in a hash table**, to replace, delete and move them.
- **The archive is read in pieces of 64 KB**, headers and small objects many at a time. A small object is loaded as a whole, since its tables stand in no order.
- **What's written goes out in pieces of 64 KB** too. Large contents go from file to file in the kernel.
- **Names stay where they are.** They're stored once, in memory that never moves, and are a number from then on.

Two things were found by measuring and repaired: npkar asked after every member whether the archive was still the same, and not once at the end, and it made a table for GCC's own code for every object, also if there was none. `s` took 0.095 s before and 0.067 s since.
