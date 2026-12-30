# 01 — The Kinds of Archives, Byte for Byte

`tests/model.py` writes all of these, and `cases_format.py`, `cases_index.py`, `cases_thin.py`, `cases_kinds.py` and `cases_windows.py` hold it against GNU `ar` 2.46 and `llvm-ar` 20.1.8. Where this text and the model part, one of them is wrong: find out which by trying.

## 1. What all kinds share

An archive is 8 bytes of magic, then members. Before each stands a header of 60 bytes, all of it text:

| Bytes | Width | Field | Form |
| ---: | ---: | :--- | :--- |
| 0 | 16 | name | by kind |
| 16 | 12 | date | decimal, seconds since 1970 began |
| 28 | 6 | owner | decimal |
| 34 | 6 | group | decimal |
| 40 | 8 | mode | octal |
| 48 | 10 | size | decimal |
| 58 | 2 | end | `` ` `` and a newline (`60 0A`) |

- Numbers begin at the left, and spaces fill the field.
- Behind contents of odd length stands one byte of padding, a newline, also at the end of the file. The size doesn't count it (`case:odd_member_is_padded`).
- An archive without members is its 8 bytes (`case:empty_archive`).

**What fits.** The size has 10 digits, so a member has at most 9,999,999,999 bytes. The date has 12 characters, a minus sign included. Owner and group have 6 digits. A size or date that doesn't fit is an error before anything is written (`NPKAR-ARC-010`). An owner or group that doesn't fit is stored as 0, with a warning (`NPKAR-ARC-017`): it's of no use to anybody but `tv`, and who has such a number should be able to use `U`. GNU `ar` stores its first six digits, which are somebody else's.

**Values of the fields.** Without `U`: date, owner and group 0, mode 644 (`case:headers_say_nothing_of_the_machine`). With `U`: what the file has, and the whole mode with the file's type, such as `100755` (`case:headers_with_the_files_own_data`). The kinds of §6 have the permissions alone, `755`; a member that was one already keeps what it has (`case:modes_of_files_in_other_kinds`). If the variable `SOURCE_DATE_EPOCH` is there, its number is the date of all new members then, but not that of the index (`case:dates_from_the_environment`). The number is read as C reads one: what follows it doesn't count, `0x` and `0` in front mean the bases 16 and 8, and without any digit it's 0 (`case:odd_dates_of_the_environment`). A member that stays in an archive keeps its fields as numbers, also without `U` (`case:stored_fields_are_kept`).

## 2. The usual kind (`ArchiveKind.Gnu`)

Magic `!<arch>\n`. The order is: index, long names, members (`case:order_of_the_special_members`).

**Names.** A name of 1 to 15 bytes stands in the header with `/` behind it. A longer one is a row in the table of long names, and the header has `/` and the row's place, in decimal (`case:names_up_to_15_bytes_stand_in_the_header`). Names may have any byte but 0 (`case:names_may_have_any_bytes`). A short name that a reader would take for something else stands in the table too: one that begins with `/`, `#1/` or `__.SYMDEF`, `#1` itself, and `ARFILENAMES`, which old archives have for `//` (`case:names_that_look_like_something_else`). All readers find it there.

**Table of long names.** A member with the name `//`. Its date, owner, group and mode are empty, not 0. Each row is the name, `/` and a newline. If the table's length is odd, a newline follows, and here the size **does** count it. Each long name has a row of its own, also if it's there twice (`case:each_long_name_has_a_row_of_its_own`).

**Index.** A member with the name `/`; date, owner, group and mode 0 (with `U` the date is the time of now). It holds:

| Part | Form |
| :--- | :--- |
| number of symbols | 32 bits, highest byte first |
| for each symbol, where the header of its member begins, from the start of the file | 32 bits each, highest byte first |
| the names in the same order | each with a 0 behind it |
| padding to an even length | a 0, which the size counts |

It's there if at least one member is an object, even one without symbols: then it's four bytes of 0 (`case:index_without_symbols`). With no object there's none, whatever `s` says (`case:no_index_without_objects`). The order is that of the members and, within one, of its symbols (doc 03 §1). A name that two members define is there twice (`case:index_has_a_symbol_twice`).

**Worked example** (`case:worked_example`). `ar rc x.a a.txt an_object_with_a_long_name.o`, where `a.txt` holds `x` and the object of 488 bytes defines `foo`:

| Place | Bytes |
| ---: | :--- |
| 0 | `!<arch>\n` |
| 8 | header of `/`, size 12 |
| 68 | `00 00 00 01`, `00 00 00 E8`, `foo`, 0 |
| 80 | header of `//`, size 30 |
| 140 | `an_object_with_a_long_name.o/\n` |
| 170 | header of `a.txt/`, size 1 |
| 230 | `x` and a newline |
| 232 | header of `/0`, size 488 |
| 292 | the object |
| 780 | the end |

The index says 232 (`E8`), where the header of the object begins. That already counts the index itself and the table of names.

## 3. An index of 64 bits (`Gnu` with `wide`)

If a member that's in the index begins at 4,294,967,296 or later, the index is called `/SYM64/`, and its number of symbols and all places have 64 bits (`case:index_with_64_bits`). It's filled with zeros to a multiple of 8. GNU `ar` was tried with four archives of 4.3 GB: a member that isn't in the index may be as far behind as it likes, and a listed one at 4,294,967,294 leaves 32 bits. For the other kinds `llvm-ar` decides: there the last member of all counts, and the length only has to be even. The variable `SYM64_THRESHOLD`, which `llvm-ar` has too, lowers the limit, so that tests don't need such files.

The wider index moves all members. So: work out the places with 32 bits; if the last one that's in the index is over the limit, work them out once more with 64. They only grow, so there's no third time. If such an archive is changed and 32 bits are enough again, it gets them (`case:index_with_64_bits_isnt_kept`).

## 4. Places in one formula

```
first_member = 8 + (index: 60 + index_len) + (long names: 60 + table_len)
place[0]     = first_member
place[i+1]   = place[i] + 60 + padded_len(stored_len[i])
```

`stored_len` is 0 for a member of a thin archive, and has the name in front for the BSDs' kinds. All sums are of `int64`; the most that can come is 100,000,000 members of 10 GB, which is below 2^63. The seed has `padded_len`, `digits_of` and `index_byte`; NIKOS shows that they can't overflow.

## 5. Thin archives (`ArchiveKind.GnuThin`)

Magic `!<thin>\n`. Index and table are as in §2, and then come headers only (`case:thin_archive`). The size in a header is the one that the file had when it was added; it isn't looked at again (`case:thin_member_keeps_the_size_it_had`).

- **An archive without members isn't thin.** `rcT` without files writes `!<arch>\n`, as the kernel's build does all the time, and `rT` makes a thin one of that later (`case:thin_archive_without_members`). A thin one whose last member goes stays thin (`case:thin_archive_stays_thin`).

- **Every name is in the table**, however short. Neighbours that were named alike on the command line share a row (`case:thin_neighbours_share_a_name`); two ways of writing one path don't. GNU `ar` writes `/ROW` over the name that would stand in the header of an ordinary archive. If that has 15 bytes, the slash behind it stays, as the last byte of the field, and all readers skip it (`case:thin_names_of_15_bytes_leave_a_slash`). For a new file that's the last part of its path, or with `P` the whole, and never with `f`. A member that was in an archive already has what its header had there.
- **Paths start at the archive.** A path from the root is stored as it is. Any other is stored as the way from the archive's directory to the file (`case:thin_names_start_at_the_archive`): both are made absolute with all symbolic links followed, that of the file itself too, what they share at the front goes, and each directory left on the archive's side is a `..` (`case:thin_names_look_through_links`). That holds as well if the archive's own path begins at the root (`case:thin_archive_by_its_whole_path`). If the archive itself is a link, the way begins where the link is, for by that name it's read (`case:thin_archive_that_is_a_link`).
- **Reading** goes back: a relative name is added to the directory of the archive as it was given. What stands in front of the archive's last part stands in front of the name, `./` included. `t` shows that path (`case:thin_list_leads_from_here`, `case:thin_paths_begin_as_the_archive_was_given`).
- **An archive as a member is opened** (`case:archive_in_a_thin_archive_is_opened`). For each member of an ordinary archive there's a header `/ROW:PLACE`: the row has the archive's path, and PLACE is where the member's header begins in it. The members of a thin archive are taken over with paths from the new archive (`case:thin_archive_of_thin_archives`). All have the fields that they have there, also without `U`. They're added as one block, in their order, at the end or at PLACE (`case:opened_archive_at_a_place`), also by `r`: they replace nothing. But a later file of the same command takes the place of one of them that has its name (`case:thin_member_of_an_opened_archive_is_replaced`). If one can't be read, that's an error (`case:opened_archive_whose_file_is_gone`), and so is an archive that's damaged (`case:opened_archive_that_is_damaged`). If ROW and PLACE together are too long for the 16 bytes of the field, that's an error (`NPKAR-ARC-010`, `case:thin_archive_with_numbers_that_dont_fit`).
  Reading follows the header in the other archive: name, size and the other fields come from there. If that archive is gone, or no member begins at that place any more, the member is called `ARCHIVE:PLACE`, and only what needs its contents is an error (`case:thin_member_in_an_archive_that_has_changed`). A thin archive with a member in itself is refused (`NPKAR-ARC-009`, `case:thin_archive_that_contains_itself`).
- **`x` is refused** (`case:thin_members_arent_extracted`).
- **To make one of the other is refused**, both ways, if it has members (`case:ordinary_archive_doesnt_become_thin`, `case:thin_archive_needs_T_again`). `d`, `m` and `s` leave a thin archive thin without `T`, and with it they refuse an ordinary one (`case:T_changes_no_ordinary_archive`). `mc` adds files to a thin one without `T` too, and so do `r` and `q` if it has no members. Then an archive among the files is a member like any other: only `T` opens it, and only if it's no member already (`case:thin_archive_without_T_takes_an_archive_as_a_file`).
- **A file that's gone** is no reason to refuse the archive: it can be listed, and the member deleted. To print it, or to make the index, is an error that names the file (`case:thin_member_whose_file_is_gone`), and the others are printed all the same (`case:thin_archive_prints_what_is_there`).

## 6. The other kinds

`--format` chooses one. Without it, an archive that's there keeps its kind (`case:changing_an_archive_of_the_bsds`, `case:changing_an_archive_of_macos`, `case:changing_an_archive_of_windows`). With it, one that's there gets that kind as soon as something is changed (`case:format_of_an_archive_that_is_there`). Only a thin archive stays what it is, and `T` goes with the usual kind alone (`case:only_the_usual_kind_is_thin`).

### 6.1 The BSDs (`ArchiveKind.Bsd`)

- **Every name is `#1/N`**: the N bytes behind the header are the name and zeros, and the size counts them. There are as many zeros as it takes for the contents to begin at a multiple of 8 (`case:format_bsd`), counted as if there were no index. An index `__.SYMDEF` doesn't change that, since its length is a multiple of 8.
- **Index**: a member `__.SYMDEF` with three zeros behind its name, date 0 and mode 0. All numbers have 32 bits, lowest byte first: the length of the pairs in bytes; for each symbol a pair of its name's place in the names and its member's header; the length of the names; the names, each with a 0. Zeros fill it so that the next header begins at a multiple of 8. The length of the names doesn't count these, the member's size does.
- Without an object there's no index (`case:format_bsd_without_objects`), unless the first member is called like one of §7: a reader would take it for the index, so an empty one stands in front. With `S` that's an error (`NPKAR-ARC-019`, `case:members_called_like_the_index_of_the_bsds`); `llvm-ar` loses the member. This holds for macOS too. With one that has no symbols, the length of the names is 3, and they're three zeros (`case:other_kinds_without_symbols`). This holds for macOS as well.
- When a place needs 64 bits, the index is the `/SYM64/` of §3, in front of members with names of this kind (`case:index_with_64_bits_of_other_kinds`). That's what `llvm-ar` writes.

### 6.2 macOS (`ArchiveKind.Darwin`)

As the BSDs', with some differences (`case:format_darwin`):

- Contents are filled with newlines up to a multiple of 8, and the member's size **counts** these.
- The index is there in any case, also empty (`case:format_darwin_without_objects`).
- Members of one name have the dates 1, 2, 3 and so on without `U`, since debuggers find an object by its name and date (`case:dates_of_equal_names_for_macos`). They're numbered anew with each change. A date above the number of members is a real one, and stays.
- When a place needs 64 bits, it's called `__.SYMDEF_64`, whose 12 bytes need no zeros, and all its numbers have 64 (`case:index_with_64_bits_of_other_kinds`).

A new archive, or one without members, whose first member is a Mach-O object is of this kind, without `--format` (`case:objects_of_macos_get_their_own_kind`): GNU `ar` for Linux makes an archive without an index then, which is of no use to any linker.

### 6.3 Windows (`ArchiveKind.Coff`)

`case:format_coff` has the whole of it. Headers and short names are as in §2.

- **First index**: as in §2, and there in any case. A name that several members define is in it once, for the first of them (`case:format_coff_has_a_name_once`).
- **Second index**, of the same names, called `/` as well, with numbers from the lowest byte up: the number of members (32 bits), the place of each member's header (32 each), the number of symbols (32), for each symbol the number of its member from 1 (16 each), and the names, each with a 0, **sorted by their bytes**. The numbers are in the order of the names.
- **Third index**, `/<ECSYMBOLS>/`, behind the table of long names, for ARM64EC (`case:format_coff_for_arm64ec`). It's there if the archive has code for ARM64 (`AA64`, `A641` or `A64E`, or LLVM's own code for one of these and Windows) and code that isn't ARM64's own: objects of Windows for any other processor, and LLVM's code for x86-64 or ARM64EC. The names of all that are in this index then, and not in the first two. ELF, Mach-O and LLVM's code for other processors stay there (`case:format_coff_for_arm64ec_goes_by_the_triple_of_llvms_code`). It has the number of symbols (32 bits, from the lowest byte up), for each the number of its member from 1 (16 each), and the names, each once and with a 0, sorted by their bytes. Zeros make its length even, and the size counts them. Without a symbol it isn't there. `__IMPORT_DESCRIPTOR_*`, `__NULL_IMPORT_DESCRIPTOR` and `\x7f*_NULL_THUNK_DATA` of ARM64's own objects are in both, and win over the same name of another object (`case:format_coff_for_arm64ec_lists_imports_twice`). All of this was found by trying `llvm-ar` with a thousand mixtures. With an index of 64 bits, `llvm-ar` 20.1.8 forgets the length of this one, and its places are wrong; `npkar`'s aren't.
- **Table of long names**: each row ends in a 0, not in `/` and a newline, and members of one name share it. The padding is a newline.
- When a place needs 64 bits, there's only the index of §3, with each name once, and none if there's no symbol. The third one stays.
- With `S` there's no index, and the rows of the table end as in §2 (`case:format_coff_without_an_index`). Nothing tells such an archive from a usual one, so `--format` has to be given again.
- More than 65,535 members don't fit into 16 bits and are an error (`NPKAR-ARC-011`).

Without `--format`, objects of Windows get the usual kind, as from GNU `ar` (`case:index_of_windows_objects`). GNU `ld` and `lld` read both.

### 6.4 AIX (`<bigaf>`)

Not read and not written. It's refused by its name (`NPKAR-ARC-002`, `case:archive_of_aix`).

## 7. Reading what others wrote

The kind is found by looking, in this order: the magic; then the first special member or the first name that only one kind has (`#1/`, `__.SYMDEF`, a second `/`; `//` and a slash behind a name belong to the usual kind). BSD and macOS look alike until a member is Mach-O and the contents of all begin and end at a multiple of 8, or the index is `__.SYMDEF_64`; then it's macOS (`case:objects_of_macos_among_others_of_the_bsds`). A special member of Windows says so whatever else is there (`case:changing_a_wide_archive_for_arm64ec`). An archive that shows none of this is of the usual kind.

**Special names, in every kind of archive**: `/`, `//`, `/SYM64/`, `/<ECSYMBOLS>/` and whatever else begins with `/<` and ends with `>/`, `__.SYMDEF`, `__.SYMDEF SORTED`, `__.SYMDEF_64`, `__.SYMDEF_64 SORTED`. They are never members (`case:index_of_the_bsds_is_no_member`, `case:windows_archive_has_three_special_members`), but for the last four: these are an index at the beginning of the archive only, and a file's name anywhere else (`case:members_called_like_the_index_of_the_bsds`).

| What's there | What `npkar` does |
| :--- | :--- |
| a name in the table that ends in a 0, or in a newline alone if the table has neither a 0 nor a slash and a newline | takes it (`case:table_with_other_row_ends`) |
| two indexes in front of the table | only a 0 ends a name in it, as Windows has it, if there's one (`case:windows_name_with_a_newline_behind_a_slash`) |
| no end behind the last name in the table | takes what's left, without a slash or a newline at the end (`case:table_whose_last_row_has_no_end`, `case:table_whose_last_row_ends_in_a_slash`) |
| a newline or a backslash in a long name | is part of the name (`case:long_name_with_a_newline`, `case:long_name_with_a_backslash`) |
| `/0             /`: a long name, and the slash that GNU `ar` leaves there in thin archives (§5), and old versions in others | the long name (`case:slash_left_behind_a_long_name`) |
| a table of long names with the name `ARFILENAMES/` | the table (`case:table_with_its_old_name`) |
| a 0 in a name in a header | the name ends there (`case:zero_in_a_short_name`) |
| a short name without a slash | the name without the spaces at its end (`case:names_without_a_slash`) |
| a name without a slash at its end that has one with only digits behind it: GNU `ar` writes a shorter name over `/ROW` and leaves the last digits | the name up to that slash (`case:names_with_digits_left_behind`) |
| a name of more than 65,535 bytes in the table | error, as no path is as long (`case:name_without_an_end`) |
| `/<HYBRIDMAP>/`, `/<XFGHASHMAP>/` | passes over it. A change leaves it out, and a warning says so (`NPKAR-ARC-020`, `case:other_special_members_of_windows`) |
| no padding behind the last member | takes it (`case:last_member_without_its_padding`) |
| newlines behind the last member | ignores them, up to 59 (`case:newlines_behind_the_last_member`) |
| spaces in front of a number | passes over them (`case:numbers_at_the_right_of_their_fields`) |
| an empty field for date, owner, group or mode | 0 (`case:empty_fields`) |
| a minus sign in front of a date | a date before 1970 (`case:date_before_1970`) |
| such a field with something else than a number | 0, and a warning when the field is shown or used (`NPKAR-ARC-008`, `case:fields_with_other_characters`) |
| an index that makes no sense | ignores it; whatever changes the archive makes a new one (`case:damaged_index_leaves_the_members_readable`, `case:index_that_is_wrong_is_made_anew`) |
| a header that's cut off, or whose end isn't `` ` `` and a newline | error (`case:header_that_is_cut_off`, `case:header_without_its_end`) |
| a size that's no number, or beyond the end of the file | error (`case:size_that_is_no_number`, `case:member_longer_than_the_file`) |
| a long name that's not in the table, or a table that isn't there | error (`case:long_name_without_a_table`) |

A file without one of the magics of §1, §5 and §6.4 is no archive, and neither is a directory or a named pipe, which nobody waits for (`NPKAR-ARC-001`, `case:files_that_are_no_archives`, `case:pipe_in_the_place_of_a_file`).

An error names the archive and the place in it, and nothing of the archive is listed, printed or extracted before all of its headers are read. Each header is 60 bytes further on at least, so every walk ends (`case:endless_archives_end`).
