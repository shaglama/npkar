# What was tried with GNU ar 2.46 and llvm-ar 20.1.8 before the plan was written

2026-12-30, on Linux Mint 27 (Ubuntu 26.04's packages), 16 processors, other work going on beside it. Both tools were run, and nobody looked at their source. What a small job can show is a case in `tests/cases`; this page has the rest.

## Speed

10,000 objects of about 1.2 KB, named in a file of words. Each measured once with `/usr/bin/time`, so these are sizes and not benchmarks.

| Command | GNU `ar` | `llvm-ar` |
| :--- | ---: | ---: |
| `rc`, new archive | 18.88 s, 207 MB | 0.17 s, 82 MB |
| `rc --thin`, new archive | 15.75 s, 208 MB | 0.25 s, 83 MB |
| `r`, one member of these | 2.49 s, 164 MB | 0.08 s, 83 MB |
| `d`, one member | 2.68 s, 164 MB | 0.08 s, 83 MB |
| `s` | 2.33 s, 164 MB | 0.02 s, 64 MB |
| `t` | 0.09 s, 90 MB | 0.03 s, 76 MB |

`llvm-ar s` leaves an index that's there as it is, which is why it's so quick.

## How GNU ar replaces an archive

`strace` of `ar r x.a a`, without what the C library does:

```
openat("x.a", O_RDONLY) = 3
openat("stcIKy5a", O_RDWR|O_CREAT|O_EXCL, 0600) = 5
   ... the new archive is written to stcIKy5a ...
openat("x.a", O_WRONLY|O_TRUNC) = 3
   ... stcIKy5a is copied to x.a ...
unlink("stcIKy5a") = 0
```

Between the third line and the end of the copy there's no whole archive under its name. The archive was in the current directory, and so was the temporary file. A new archive is made empty first, and then goes the same way.

## More than 4 GiB

A sparse file of 4,294,966,696 bytes between two objects, 25 seconds with GNU `ar`. The index was `/SYM64/`, with the second object at 4,294,967,404. So the 64-bit index begins where 32 bits end, as the plan says; the exact limit wasn't tried (doc 05 §7).

A thin archive of a file with 9,999,999,999 bytes works with both. With one byte more, both refuse it: `file too big` and `exceeds size limit`. GNU `ar` leaves an archive of 8 bytes behind.

## Not tried

- An owner or group above 999,999 with `U`. A user's namespace here has numbers up to 165,535 only.
- Any version but these two.
