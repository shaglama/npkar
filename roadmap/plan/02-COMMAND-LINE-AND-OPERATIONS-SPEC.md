# 02 — The Command Line, the Operations, Scripts & Differences

The rule for all of this is doc 00 §2: as GNU `ar` 2.46, but for the list in §9. The cases named here run with GNU `ar`, so what they say is so.

## 1. The words of a command

```
npkar [-]OPERATION[MODIFIERS] [PLACE] [NUMBER] ARCHIVE [NAME...]
npkar -M [< SCRIPT]
npkar-ranlib [OPTIONS] ARCHIVE...
```

1. **`@FILE`** is replaced by the words in the file, before anything else is looked at. White space parts them; `'…'` holds everything in it together as it stands, `"…"` all but a backslash in front of a quote, a backslash or a newline, and outside of both a backslash takes the meaning from what's behind it (`case:quotes_in_a_file_of_words`). A backslash that's the last character of the file goes. An empty pair of quotes is an empty word. The file may be a pipe (`case:words_from_a_pipe`). The words may name another file; 2,000 replacements are an error, so a file that names itself is found, and so is a directory in a file's place (`case:file_of_words_that_names_itself`). If there's no such file, the word stands for itself (`case:words_from_a_file`, `case:file_of_words_that_names_another`, `case:file_of_words_that_isnt_there`).
2. **Letters.** The first word of all is the operation and its modifiers in any order, with a dash or without (`case:letters_with_or_without_a_dash`). All other words that begin with a dash are options, wherever they stand (`case:options_behind_the_archive`), up to a `--` (`case:names_behind_two_dashes`). If all of that names no operation, the words that are left are gone through once more in the same way, the first one as letters, and so on (`case:letters_in_several_words`). So `ar c r x.a a.o` works, and `--thin rc x.a`, and `--plugin NAME rcs x.a`, which is how `gcc-ar` calls `ar` (`case:options_before_the_operation`). A dash among letters without one in front is a `--`, and each letter behind it a word with a dash of its own (`case:dashes_around_the_letters`), which may be the operation if there's none yet (`case:letters_with_a_dash_among_them`). A long option may be cut to what still says which it is (`case:long_options_may_be_cut`, `case:long_option_that_could_be_two`). `-` alone is an error (`case:dash_alone`).
3. **Then**, in this order: PLACE, if `a`, `b` or `i` is given; NUMBER, if `N` is; the archive; the names.
4. **Which program.** If the last part of the name that it's called by has `ranlib` in it, it's `ranlib` (§8).

Exactly one operation has to be there. `s` counts as one if there's no other. Two are an error, and so are an unknown letter and a missing archive (`case:wrong_command_lines`).

### 1.1 Operations

| Letter | What it does | |
| :---: | :--- | :--- |
| `r` | add files, or replace the members of their names | §3.1 |
| `q` | add files at the end | §3.2 |
| `d` | delete members | §3.3 |
| `m` | move members | §3.4 |
| `t` | list members | §4 |
| `p` | print members | §4 |
| `x` | extract members | §5 |
| `s` | make the index | §8 |

### 1.2 Modifiers and options

| | Meaning | With |
| :--- | :--- | :--- |
| `a`, `b`, `i` | behind PLACE, or before it | `r`, `q`, `m` |
| `c` | no message when the archive is new | `r`, `q` |
| `D`, `U` | leave out dates, owners and modes, which is the default, or store them. The last one counts (`case:last_of_D_and_U_counts`) | all that write |
| `f` | cut names to 15 bytes (`case:names_cut_to_15_bytes_with_f`), those that the archive has already as well (§3). Without `P`, words are cut before they're compared too (§2) | all |
| `l TEXT`, `--record-libdeps=TEXT` | store TEXT as the member `__.LIBDEP` (`case:dependencies_of_a_library`, §3.5) | `r`, `q` |
| `L` | add the members of archives instead of the archives (`case:adding_the_members_of_an_archive`) | `q` |
| `N` | the NUMBERth member of a name, from 1 (`case:number_must_be_positive`, `case:number_that_is_only_partly_one`, `case:number_with_blanks_around_it`) | `d`, `x` |
| `o` | extracted files get the member's date | `x` |
| `O` | show where contents begin | `t` |
| `P` | whole paths, stored, kept and compared (§2, §3) | all |
| `s`, `S` | make an index, which is the default, or leave it out and drop one that's there (`case:index_is_dropped_with_S`). The last one counts (`case:last_of_s_and_S_counts`) | all that write |
| `T`, `--thin` | a thin archive (doc 01 §5) | all that write |
| `u` | replace only by newer files | `r`, and `q` with `s` or `S` |
| `v` | say what's done | all |
| `V`, `--version` | print the version, and end | |
| `h`, `--help` | print the options, and end | |
| `--output DIR` | where to extract to. The directory has to be there | `x` |
| `--format KIND` | the archive's kind (doc 01 §6): `gnu`, `bsd`, `darwin` or `coff`. `default` says nothing | all that write |
| `--plugin NAME`, `--target NAME`, `-X32_64` | taken without effect: every known kind of object is read (`case:target_of_another_machine`) | all |
| `--json-diag[=FILE]` | messages as JSON (§10, `case:messages_as_json`, `case:report_with_all_parts`). FILE is written over only if it's empty, an earlier report, or no ordinary file, so a word in the wrong place costs no archive (`case:report_that_has_no_place`, `case:report_writes_over_reports_only`) | all |
| `--json` | the list as JSON (§4.3) | `t` alone; with others, or with `s`, it's an error (`case:json_goes_with_t`) |
| `--check` | look for faults in archives (§8.3) | an operation of its own, and modifiers that change something are an error with it (`case:check_goes_with_nothing_else`) |

`N` with another operation than `d` and `x`, and `u` with another than `r`, are errors (`case:modifiers_that_dont_fit`). With `s` and `ts` they mean nothing (`case:letters_without_a_meaning_for_s`). **`mc` is `r`** (`case:moving_with_c_is_replacing`). Other modifiers that don't fit have no effect, as with GNU `ar`.

The help has `[D]`, `[T]` and `@<` in it: Meson finds out by these what an archiver can do (`case:help_that_builds_read`). If the variable `POSIXLY_CORRECT` is there, the first word that's no option ends the options (`case:options_with_POSIXLY_CORRECT`).

`npkar --version` begins with `npkar`, the version, and `(compatible with GNU ar 2.46)`, since configure scripts look for the word GNU.

## 2. How names are compared

A member's name is always taken as it's stored. What's compared with it depends on the operation:

| | Without `P` | With `P` |
| :--- | :--- | :--- |
| `r` | the last part of the file's path with the last part of the member's name | whole with whole |
| `t`, `p`, `x`, `d`, `m` | the last part of the word with the whole name (`case:names_are_compared_without_their_directory`, `case:stored_paths_are_compared_whole`) | whole with whole |
| `t`, `p` in a thin archive | last part with last part (`case:thin_members_without_P`) | the word with the path that `t` shows |
| `d`, `m` in a thin archive | the last part of the word with the whole name, so a path is never found | the word with the path that `t` shows (`case:thin_members_have_their_whole_path_with_P`) |
| PLACE | whole with whole (`case:place_is_compared_whole`) | the same |

With `f`, the first 15 bytes of a last part count, but not of a whole name (`case:names_are_cut_with_f`). So `rPf` doesn't find a name again that it has cut itself (`case:names_with_P_are_compared_as_they_are`).

**Each word takes the first member of that name that this command hasn't dealt with yet** (`case:each_name_takes_the_next_member`, `case:each_name_is_another_member`): `r 1/a 2/a` replaces the first `a` and then the second, and adds when there's none left. With `N` it takes the NUMBERth of these. For `m` alone, a member may come as often as it's named, and the first of its name is the one that stands first by then (`case:moving_a_name_twice`). The members are dealt with **in the order of the command** (`case:table_of_some_members`), and without names in the order of the archive.

If a word finds nothing, `t`, `p` and `x` say so with the warning `NPKAR-ARC-005`, and the exit code stays 0 (`case:table_of_what_isnt_there`, `case:extracting_what_isnt_there`). `d` says it with `v` only, on standard output (§3.3). For `m` it's an error (`case:moving_what_isnt_there`).

## 3. Changing an archive

If a member is added, replaced, moved or deleted, a new archive is made and takes the place of the old one (§6), also if a member is replaced by the same bytes. The index is made anew then, unless `S` is given (`case:index_follows_every_change`). **If nothing of this happens, the archive isn't touched** (`case:archive_is_written_only_if_something_is_done`): so `rs x.a` without files makes no index, and `dS` that finds nothing drops none. `s` alone always writes, and so does `ts`, which lists nothing then (`case:index_comes_with_a_change`).

**Paths.** When an archive that has paths from `P` is written without `P`, every name in the table of long names is cut to its last part. Those in headers stay as they are, and so do those of a thin archive (`case:stored_paths_need_P_again`). That holds for `s` and `ranlib` too. The manual of GNU `ar` announces it. `f` cuts the names in that table to 15 bytes in the same way, whatever the operation (`case:old_names_are_cut_with_f`).

If the archive isn't there, `r`, `q`, `d` and `m` make it, with the message `creating ARCHIVE` on standard error unless `c` is given (`case:new_archive_is_announced`, `case:deleting_from_an_archive_that_isnt_there`). `m` with a name fails then, and leaves none. For `s` it's an error. A file that's there and is no archive is never overwritten (`case:file_that_is_no_archive_isnt_overwritten`). An empty file is none.

If a file can't be read, or is a directory, nothing is changed at all (`case:missing_file_changes_nothing`, `case:directory_is_no_member`). A file is as long as the system says: a device, or a file of `/proc`, becomes an empty member (`case:special_files_go_by_their_size`).

### 3.1 `r`

For each file in the order of the command: the first member of its name is replaced and **keeps its place**; if there's none, the file goes to the end (`case:replaced_member_keeps_its_place`, `case:only_the_first_of_equal_names_is_replaced`). A member that this command has added isn't replaced by a later file of the same name; the exception is one that came out of an archive that a thin one opens (doc 01 §5).

- **With `a`**, each file goes right behind PLACE, so several stand in the opposite order (`case:adding_behind_a_member`). **With `b` or `i`** each goes right before it, so they stand in order (`case:adding_before_a_member`). A member that's replaced moves there too (`case:replaced_member_moves_with_a_place`). If there's no such PLACE, that's the end (`case:unknown_place_is_the_end`). PLACE is looked up again for each file, so it may be one that this command has added (`case:new_member_that_is_the_place`), or the very member that's replaced (`case:replacing_the_place_itself`).
- **With `u`**, a file replaces a member only if its date is later, in whole seconds (`case:newer_files_only_with_u`). If it isn't, the member is left for the next file of its name (`case:two_files_that_may_be_newer`). Without `U`, a new member gets the date 0, and any file is newer than that: a warning says so (`case:u_without_dates_is_said_to_be_useless`).
- **`v`** prints `r - FILE` for what's replaced and `a - FILE` for what's added, with the name as it was given (`case:adding_and_replacing_with_v`, `case:names_with_v_are_as_given`).

### 3.2 `q`

All files go to the end, whether their names are there or not (`case:quick_append_never_replaces`), or to PLACE by the rule of §3.1 (`case:quick_append_to_a_place`). `v` prints `a - FILE`. **`qs` and `qS` are `r`** (`case:quick_append_with_s_replaces`). With `L`, an archive stands for its members (`case:adding_the_members_of_an_archive`). They're added as one block in their order (`case:members_of_an_archive_at_a_place`), with their own fields if `U` is given (`case:adding_the_members_with_their_own_fields`) and none otherwise. Of a thin archive they're the files (`case:members_of_a_thin_archive_with_L`). An archive among the members isn't opened again. `qs` with `L` adds all the same, and `L` with another operation is an error (`case:L_goes_with_q`).

### 3.3 `d`

Members go, the others keep their order (`case:deleting`, `case:deleting_one_of_equal_names`). `v` prints `d - NAME`, and ``No member named `NAME'`` on standard output for one that isn't there (`case:deleting_with_v`).

### 3.4 `m`

Members go to the end, in the order of the command (`case:moving_to_the_end`), or to PLACE by the rule of §3.1 (`case:moving_to_a_place`). If PLACE is the member itself, that's the end, or another member of its name (`case:moving_the_place_itself`). `v` prints `m - NAME`.

### 3.5 `l`

`l TEXT` puts the name `__.LIBDEP` behind the first name on the command line, for whatever operation. `r` and `q` make a member of it that holds TEXT and a 0 (`case:dependencies_stand_behind_the_first_file`); with `U`, its date is now, and its mode 644 without a type. A thin archive can't hold it, and that's an error (`case:dependencies_of_a_thin_archive`).

TEXT is the rest of the word that `l` stands in, or if it's the last letter, the next word. In a first word without a dash, each letter counts as a word with a dash of its own, so `rclP` has the text `-P` (`case:value_in_the_word_of_letters`). That's how GNU `ar` reads it.

## 4. Looking into an archive

### 4.1 `t`

One name a line. With `v`:

```
rwxr-xr-x 1000/100      2 Sep  9 01:46 2001 a
```

mode without the type, a space, owner `/` group, a space, the size in at least 6 places (`case:table_with_large_sizes`), a space, month, day in 2 places, hours and minutes, year, the name (`case:table_with_v`). Setuid, setgid and sticky show as `s`, `S`, `t` and `T` (`case:table_shows_special_modes`). With `O`, a space, `0x` and the place of the contents follow, in small hexadecimal digits (`case:table_with_places`). A file that a thin archive names has no such place, and `O` shows nothing; a member of another archive has the one in that (`case:table_with_places_of_a_thin_archive`). A field that's no number stands as 0, with a warning (`case:fields_with_other_characters`).

**Dates are local.** `TZ` counts: a rule such as `EST5EDT,M3.2.0,M11.1.0`, or the name of a file below `/usr/share/zoneinfo`; without it, `/etc/localtime`; if all of that says nothing, UTC (`case:table_in_local_time`). `../npkcee/src/source/clock.npk` has all of this. Months are English whatever the language.

### 4.2 `p`

The contents, one behind the other. `v` puts an empty line, `<NAME>` and an empty line in front of each (`case:printing_with_v`). A file that a thin archive names is printed as it is now (`case:thin_member_is_printed_as_it_is_now`). If standard output can't take it all, that's an error (`case:standard_output_that_is_full`), for `t` as well (`case:table_that_cant_be_written`). If nobody reads it any more, the program ends without a word (`case:reader_that_goes_away`).

### 4.3 `t --json`

One `ArchiveListingV1` on standard output (`npkar-contracts.schema.json`, `case:list_as_json`): the kind and the size of the archive, each member with its fields and places, and the index with its names (`case:list_as_json_of_every_kind`). It's what `tests/ar_audit.py` writes about an archive too, so both can be compared.

- A member of a thin archive has the `path` of its file from here, and one of another archive the place of its header there as `inside` (`case:list_as_json_of_a_thin_archive`).
- With names, only these members are listed, in the order of the command, and only their symbols; the numbers of the members are those of this list (`case:list_as_json_of_some_members`).
- An archive of Windows with the third index of doc 01 §6.3 has its names as `ecSymbols`.
- A field that's no number stands as 0. A symbol whose place is no member's is left out. `--check` says what's wrong.
- Each member and each symbol has a line of its own, so `grep` and `diff` are of use too.

## 5. `x`

Each member is written to a file of its name in the current directory, or in that of `--output`.

- **Name.** The whole stored name, directories included, with `P` or without. The directories have to be there (`case:name_with_directories`). A path that begins with a slash or has a `..` in it is cut to its last part, with a warning (`case:names_that_lead_out_of_the_directory`). If nothing is left, or `.` or `..`, that's an error (`case:names_with_nothing_left`).
- **Writing.** An existing file is opened and emptied, and a link is followed, as by GNU `ar`. If that can't be done, the file is left alone (`case:extracting_over_a_protected_file`). The archive itself isn't written over (`case:extracting_over_the_archive_itself`). If writing fails half way, what was written is removed (`case:half_a_file_is_removed`); if the file is a link, what it leads to is emptied, and the link stays (`case:half_a_file_behind_a_link`). A link may also lead to a device or a pipe (`case:extracting_to_a_device`). A named pipe that nobody reads is an error (`case:extracting_into_a_pipe`).
- **Mode**: the member's 12 lower bits, whatever the umask (`case:extracted_file_has_its_mode`). **Date**: now, or with `o` the member's (`case:extracted_file_has_its_date_with_o`). The owner isn't changed.
- `v` prints `x - PATH` before each, where PATH begins with what `--output` says (`case:extracting_to_a_directory`).
- Of equal names the last one stays when all are extracted (`case:extracting_equal_names`).
- The first error ends the command; what was extracted before stays.

## 6. Writing an archive

GNU `ar` writes the new archive to a temporary file, then empties the old one and copies that into it. If the disk is full or somebody presses Ctrl-C during the copy, half of a library is left. `npkar`:

1. **Take a turn.** If the archive is there, it's locked before it's read (`F_OFD_SETLK`), and stays so until the new one is in its place. Whether it's there is asked once, by opening it for the lock: whoever found none makes a new one, also if another one appears a moment later (step 3). Another `npkar` waits for that, and then looks at the new one. So when `make -j` adds objects to a library one by one, none gets lost, and none fails: with GNU `ar`, 279 of 300 did. If half a minute passes in which nobody has written to the archive, it goes on without a lock, and a warning says so (`NPKAR-FILE-008`). Other programs don't notice; `flock` has locks of another kind.
2. **Find the file.** If the archive is a symbolic link, that's followed to the end, so a link stays a link (`case:link_to_an_archive_stays_a_link`). All else of its path is left to the kernel: there's no archive at `build/` or `missing/../x.a` (`case:new_archive_at_a_path_that_isnt_there`), and it does no harm if a directory above the current one is closed (`case:archive_below_a_closed_directory`). If the archive is there, `faccessat2` with `AT_EACCESS` has to allow writing: who takes that right away means the archive, also if the directory would let a new file take its place (`case:archive_that_cant_be_written`).
3. **Make the new one** in the same directory, without a name (`O_TMPFILE`), or where the file system can't do that, as `.npkar-PID-N`. Everything is written before the old one is touched, and has arrived: over a network, or where there are quotas, only the end of a descriptor tells of an error, so a second descriptor is closed first. If somebody has changed the archive meanwhile, or put another one in its place, that's an error (`NPKAR-FILE-004`), and theirs stays. If an archive appears where there was none, all begins again with that. If nothing can be made in the directory, that's an error, as for GNU `ar`.
4. **Give it what the old one had**: owner, group, mode (`case:archive_keeps_its_mode`), and extended attributes with the access list. What it got from its directory instead goes (`case:archive_keeps_its_attributes`). Setuid goes too, and setgid if the group may run the file, as whenever somebody writes to a file (`case:archive_loses_the_bits_that_run_it_for_others`). A new archive has 666 less the umask (`case:new_archive_obeys_the_umask`), or what its directory's access list says.
5. **Put it in place.** Where there's no archive yet, `linkat` gives the new file its name, unless another file has it by then. One that has a name already gets the new one by `renameat2` with `RENAME_NOREPLACE`, or by `link` where the file system can't do that. Only where it knows neither, npkar looks first and renames then, and what appears in between is lost. Where there's one, `linkat` can't replace it: the new file gets the name `.npkar-PID-N`, and `rename` moves that over the old one, which is one step for everybody who looks.
6. **Fill the old file instead**, from the finished copy, which has the name `.npkar-PID-N` by then, if the new one can't take its place without a loss: the old one has a second name (`case:second_name_of_an_archive_sees_the_change`); its owner, group or an attribute can't be kept; or `rename` fails, as with a file that's mounted by itself in a container (`EBUSY`). That's what GNU `ar` always does, and a crash in the middle can still do harm. The copy stays until all is written, and if filling fails, it stays for good and the message says where it is (`NPKAR-FILE-007`).
7. **Nothing else is left behind** (`case:nothing_else_is_left_behind`), whatever error there is. Only a kill can leave one `.npkar-PID-N`: between the two calls of step 5, during step 6, and anywhere where there's no `O_TMPFILE`. There, a lack of memory can too. It's a whole archive or the beginning of one, and never under the archive's name. `npkar` doesn't remove those that others have left.

A named pipe or a device as the archive is an error.

## 7. Scripts (`-M`)

The language of the MRI librarian, from standard input, which is read to its end before the first command is done.

- One command a line, in large, small or mixed letters (`case:script_in_mixed_letters`). Its name is one at the beginning of a line only, so a file may be called `save` (`case:script_with_files_called_like_commands`).
- Spaces, tabs and commas part names, and `(` and `)` are words of their own. A name may have all other characters (`case:script_with_other_characters`).
- `*` or `;` begins a comment, also in the middle of a word (`case:script_with_comments`).
- A `+` that stands alone at the end of a line takes the next one in (`case:script_with_long_lines`).
- A carriage return at the end of a line is no part of it (`case:script_with_line_ends_of_windows`), and the last line needs no newline (`case:script_without_a_last_newline`).

| Command | What it does |
| :--- | :--- |
| `CREATE FILE` | begin a new archive, which replaces whatever is there when it's saved (`case:script_writes_over_what_is_there`) |
| `CREATETHIN FILE` | the same, thin (`case:script_makes_a_thin_archive`) |
| `OPEN FILE` | begin with an archive that's there. A thin one stays thin (`case:script_keeps_a_thin_archive_thin`) |
| `ADDMOD FILE, …` | add files **at the front**, in their order (`case:script_makes_an_archive`) |
| `ADDLIB FILE` | add all members of an archive, **each at the front**, so in the opposite order (`case:script_adds_a_library`), and with the fields that they have there (`case:script_keeps_the_fields_of_a_library`). `()` behind it says nothing (`case:script_adds_nothing_twice_by_accident`) |
| `ADDLIB FILE (NAME, …)` | add these members at the front, in the order of the list (`case:script_adds_a_part_of_a_library`). Each name takes the next member that has it (`case:script_adds_members_of_one_name`) |
| `DELETE NAME, …` | delete all members of these names (`case:script_takes_all_of_one_name`). If there's none, that's an error (`case:script_with_names_that_arent_there`) |
| `REPLACE FILE, …` | replace all members of these names, each in its place (`case:script_replaces_neighbours`). One that isn't there is added at the end, with a warning, from the last name to the first (`case:script_takes_names_from_the_last`) |
| `EXTRACT NAME, …` | write the first member of each name to the current directory (`case:script_extracts`), from the last name to the first. A file that's new can be one (`case:script_extracts_a_new_file`) |
| `LIST` | `Current open archive is NAME`, then the members: as with `tv` those that come from an archive, by the path in the script those that are files yet (`case:script_lists`) |
| `DIRECTORY FILE [(NAME, …)] [OUTPUT]` | the table of an archive, or of all members of these names, from the last name to the first, on standard output or in a file (`case:script_writes_a_directory`). An archive or an object isn't written over: in `DIRECTORY x.a foo.o` the brackets are missing (`case:script_with_a_directory_over_an_archive`) |
| `VERBOSE` | tables of `DIRECTORY` as with `v` from here on, and `x - NAME` for `EXTRACT`; or, if that's so already, as without. `LIST` turns it on too (`case:script_shows_tables_with_v`) |
| `CLEAR` | throw away all members, also those that were there when the archive was opened (`case:script_starts_over`, `case:script_clears_an_archive`) |
| `SAVE` | write the archive (`case:script_changes_an_archive`), and close it (`case:script_after_save`) |
| `END` | the end. What isn't saved is lost |

- An archive that a script makes has an index (`case:script_archive_has_an_index`).
- Names of members are compared whole, those of new files by the path in the script. They're stored without their directories.
- If `ADDLIB`, `DIRECTORY` or `EXTRACT` names a member that isn't there, a warning says so (`NPKAR-ARC-005`), and the script goes on (`case:script_goes_on_without_a_member`).
- The first mistake ends the script with an error and the number of its line. What was saved before stays, and nothing else is written or left behind (`case:script_with_a_mistake`, `case:script_with_a_name_too_many`, `case:script_without_an_archive`, `case:script_leaves_nothing_behind`). So does an archive or a table that can't be written (`case:script_that_cant_save`, `case:script_with_a_directory_that_cant_be_written`).
- One library may be added twice (`case:script_adds_a_library_and_a_part_of_it`).
- `LIST` names the archive as `CREATE` or `OPEN` did (`case:script_lists_by_the_name_of_the_archive`).
- An archive without members that `OPEN` opens gets its kind as a new one does (`case:script_opens_an_archive_without_members`), and `CREATE` replaces a file and nothing else (`case:script_makes_no_file_of_a_pipe`).
- What else the command line says doesn't count, but for `U`, `o`, `v`, `--output` and `--format` (`case:script_beside_other_letters`).

## 8. `ranlib`

### 8.1 Making the index

`npkar s ARCHIVE` and `npkar-ranlib ARCHIVE...` make the index and leave all else as it is (`case:ranlib_adds_an_index`, `case:ranlib_twice_changes_nothing`, `case:ranlib_takes_several_archives`). A missing file, one that's no archive, and no name at all are errors (`case:ranlib_refuses_what_is_no_archive`). Several archives are done one after the other, up to the first error (`case:ranlib_stops_at_an_error`). With options but no archive, `ranlib` has nothing to do, which is no error; without any word it's one (`case:ranlib_without_archives`).

### 8.2 Options of `ranlib`

`-D` and `-U` as in §1.2, for the date of the index; `-t` gives the archive the date of now and changes nothing in it, and is an error if there's no index (`case:ranlib_gives_the_date_of_now`); `-v`, `-V` and `--version`; `-h`, `-H` and `--help`; `--plugin NAME`; `--json-diag[=FILE]`; `@FILE`. The version or the help is the end of it, so `-version` works too (`case:ranlib_ends_with_the_first_such_letter`). Any other is an error (`case:ranlib_with_an_unknown_option`).

Of several archives, one that isn't there or is empty is an error, but the others get their index. Any other error is the end (`case:ranlib_goes_on_without_some`).

### 8.3 `--check`

`npkar --check ARCHIVE...` reads all headers, names, indexes and objects of each archive, and says what's wrong, one message for each fault (`NPKAR-ARC-016`, `case:check_finds_what_is_wrong`). It writes nothing. The exit code is 0 if there's nothing to say, and 1 if there is. An archive that can't be read has the message that `t` would have, and the next one is looked at all the same (`case:check_goes_on`).

| What | Is a fault if |
| :--- | :--- |
| fields | one isn't a number, written from the left without needless zeros. The table of long names has none but its size |
| padding | an odd length isn't filled with a newline, zeros behind a name are something else or don't fill it to a multiple of 8, or the last header isn't the end |
| names | one is empty, has a 0 in it, stands in the header where a reader takes it for something else, or isn't a row of the table; or a row is nobody's name |
| special members | one is there twice, behind others, or in an archive of another kind |
| the index | it isn't the one that `s` would make (`case:check_compares_the_index_with_the_members`): a symbol is missing or too many, in another order, or at a place where no member begins. It's a fault as well if there's none, though members have symbols |
| the second index of Windows | it doesn't have the places of all members and the names of the first one, sorted |
| the third index of Windows | it doesn't have the names of all code that isn't ARM64's own, or isn't there though it should |
| files of a thin archive | one is gone, or has another size now (`case:check_of_a_thin_archive`) |

What some archiver writes on purpose is no fault (`case:check_of_right_archives`): names without a slash in an archive without a table and an index, as in packages of Debian; names of FreeBSD without zeros; the empty owners and the order of members of Microsoft's tools; an index that Apple's tools have sorted by name. Where archivers list different symbols, each of them is right: the order of those in a compiler's own code, whether that code or the machine's counts if an object has both (`case:check_of_an_index_for_code_of_gcc`), and weak names of Windows. In an ELF object with LLVM's own code the order isn't looked at either (`case:check_of_an_index_for_code_of_clang`). The symbols of WebAssembly objects aren't looked at, since `npkar` doesn't read these.

## 9. Where `npkar` differs from GNU `ar` 2.46

The letters are the reasons of doc 00 §2. `tests/check_plan.py` compares this table with the marks of the cases, in both directions.

| Case | Why | GNU `ar` 2.46 | `npkar` |
| :--- | :---: | :--- | :--- |
| `case:extracting_over_a_protected_file` | A | removes a file that it can't write to | leaves it alone |
| `case:extracting_over_the_archive_itself` | A | puts the member in the place of the archive | error |
| `case:changing_names_of_the_bsds` | A | drops the name from the contents but not from the size, and can't read the archive any more | keeps the kind of the archive |
| `case:changing_an_archive_of_the_bsds` | A | makes an archive that it can't read | keeps its kind |
| `case:changing_an_archive_of_macos` | A | the same | keeps its kind |
| `case:changing_an_archive_of_windows` | A | drops the second index, which Windows's linker goes by | keeps its kind |
| `case:script_keeps_a_thin_archive_thin` | A | makes an ordinary one of a thin archive | keeps it thin |
| `case:number_that_is_only_partly_one` | A | takes `1x` and 4294967297 for 1, and deletes a member that nobody named | `1x` is an error, and there's no member with the other number |
| `case:replacing_the_place_itself` | A | drops the new file, and says that it replaced the old one, if that's PLACE itself or stands right behind it with `a` | replaces it |
| `case:replacing_two_of_one_name` | A | the same with the second of two files of one name, if the first was given without a directory and the two members are neighbours; if they aren't, moves the second member there | replaces both, each in its place |
| `case:replacing_two_and_adding_one_of_one_path` | A | drops the third of three files of one path in a thin archive that has two of them, and says that it's in | adds it |
| `case:paths_in_other_kinds_are_kept` | A | cuts paths in archives of the BSDs and Windows to their last parts, so that two members may have one name | keeps them |
| `case:changing_an_archive_for_arm64ec` | A | drops the third index of Windows too, and no linker finds the names of ARM64EC any more | makes it anew |
| `case:name_of_15_bytes_with_a_space` | A | ends such a name at the space when it's read again, and damages the header with the next change | reads all of it |
| `case:names_that_look_like_something_else` | A | stores `__.SYMDEF`, `#1/5` and the like in the header, and can't read the archive any more, or loses the name and a part of the contents | stores them in the table of long names |
| `case:path_with_a_newline_behind_a_slash` | A | stores a path that has a newline behind a slash, and ends it there when it reads it again | cuts it to its last part, with a warning. In a thin archive it's an error |
| `case:pipe_on_standard_input_is_no_member` | A | stores `/dev/stdin` as an empty member if it's a pipe | error |
| `case:T_with_ts_changes_no_ordinary_archive` | A | the same with `ts` | error |
| `case:T_changes_no_ordinary_archive` | A | makes a thin archive of it with `d`, `m` or `s`, and throws the contents of all members away | error |
| `case:thin_archive_with_numbers_that_dont_fit` | A | writes the place of a member in another archive over the next field if it's too long, and can't read the archive any more | error |
| `case:thin_archive_by_its_whole_path` | A | stores the ways to the files as they are from here, and can't find them again | stores the ways from the archive |
| `case:opened_archive_whose_file_is_gone` | A | leaves the member out, and succeeds | error |
| `case:archive_twice_in_a_thin_archive` | A | doesn't see what stands between or behind the members that come again, and drops it with the next change | sees all |
| `case:dependencies_of_a_thin_archive` | A | stores the way to a file that it has just removed | error |
| `case:new_archive_in_itself` | B | takes the archive that it has just begun for the file that isn't there, and succeeds | error |
| `case:other_special_members_of_windows` | B | drops members of Windows that nobody else can make, and says nothing | a warning |
| `case:name_without_an_end` | B | asks for more memory than there is if many headers have one name without an end | error |
| `case:dates_of_the_environment_that_dont_fit` | B | cuts off the last digits of a number in `SOURCE_DATE_EPOCH` that's too long, and succeeds | error |
| `case:dash_alone` | B | waits for a script, for ever | error |
| `case:script_makes_no_file_of_a_pipe` | B | waits for somebody to read a named pipe that `CREATE` names, for ever | error |
| `case:script_adds_a_library_and_a_part_of_it` | B | doesn't end | adds both |
| `case:ranlib_with_an_unknown_option` | B | says that it doesn't know it, goes on and succeeds | error |
| `case:names_with_v_that_cant_be_written` | B | succeeds, though what `v` prints can't be written | error |
| `case:opened_archive_that_is_damaged` | B | puts the name of an archive that it can't read into a thin one, and succeeds | error |
| `case:table_that_cant_be_written` | B | succeeds | error |
| `case:script_with_a_mistake` | B | goes on, writes the archive and succeeds | stops with an error |
| `case:script_replaces_neighbours` | A | drops all but the first of several members of one name that stand side by side, when they're replaced | replaces each |
| `case:script_with_a_name_too_many` | B | the same | the same |
| `case:script_that_cant_save` | B | says that it can't write the archive, and succeeds | error |
| `case:script_with_a_directory_over_an_archive` | A | writes the table of `DIRECTORY` over an archive or an object, if one stands where the file for the table is named | error |
| `case:script_with_a_directory_that_cant_be_written` | B | prints the table on standard output instead, and succeeds | error |
| `case:script_adds_members_of_one_name` | B | doesn't end if a name in the list comes again | takes the next member of that name |
| `case:script_leaves_nothing_behind` | B | leaves temporary files | leaves none |
| `case:extracting_into_a_pipe` | B | waits for somebody to read it, for ever | error |
| `case:half_a_file_behind_a_link` | A | removes the link and leaves half of the member in the file that it led to | empties the file and leaves the link |
| `case:pipe_in_the_place_of_a_file` | B | waits for somebody to write into it, for ever | error |
| `case:header_that_is_cut_off` | B | ignores what's left of the archive, and succeeds | error |
| `case:member_longer_than_the_file` | B | lists it, prints what there is, and succeeds | error |
| `case:size_that_is_no_number` | B | takes the digits in front | error |
| `case:long_name_without_a_table` | B | shows an empty name | error |
| `case:broken_object_is_just_a_file` | B | makes an index for it, and a plugin's complaint lands on standard output | takes it for a file |
| `case:windows_objects_with_odd_headers` | B | the same | takes what isn't one for a file |
| `case:full_paths_are_read_again` | C | cuts a path in a header at its first slash | reads all of it |
| `case:long_name_with_a_backslash` | C | takes a backslash for a slash, and doesn't find the member by its name | reads it as it is |
| `case:long_name_with_a_newline` | C | ends the name at the newline | reads all of it |
| `case:names_with_digits_left_behind` | C | leaves digits of the old number behind a name that it has cut, which others then take for a part of it | leaves none, and knows such names |
| `case:names_without_a_slash` | C | ends the name at the first space | cuts the spaces at the end |
| `case:index_of_the_bsds_is_no_member` | C | lists `__.SYMDEF` | knows it |
| `case:fields_that_are_full` | C | reads two fields as one number | reads each by its width |
| `case:fields_with_other_characters` | C | takes the digits in front | 0, with a warning |
| `case:empty_fields` | C | takes digits of the next field | 0 |
| `case:damaged_index_leaves_the_members_readable` | C | refuses the archive | reads the members |
| `case:thin_member_whose_file_is_gone` | C | can't even list the archive | lists it, and can delete the member |
| `case:thin_archive_prints_what_is_there` | C | can't even open the archive | prints what's there, and says what isn't |
| `case:thin_member_is_printed_as_it_is_now` | C | prints as many bytes as it had when it was added, and refuses a file that has fewer now | prints the file |
| `case:thin_member_in_an_archive_that_has_changed` | C | the same | lists it, and calls the member `ARCHIVE:PLACE` |
| `case:index_of_joined_objects_with_llvms_code` | C | has the names of one part of what `ld -r` has joined, or none, and no linker finds the others | has all |
| `case:index_of_objects_joined_by_lld` | C | has only the names in GCC's code of what `ld.lld -r` has joined | has all |
| `case:index_of_an_import_library` | C | has names of sections in the index | has the names that a program can use |
| `case:windows_name_with_a_newline_behind_a_slash` | C | ends such a name at the slash | reads all of it |
| `case:text_that_a_loader_reads_is_a_file` | C | makes an index for S-records and Intel hex, which no linker asks | takes them for files |
| `case:words_from_a_pipe` | D | takes `@FILE` as it stands if that's a pipe, as from `<(...)` | reads the words from it |
| `case:target_of_another_machine` | D | knows only the formats that it was built with | takes any, since it reads the objects of all machines |
| `case:report_with_all_parts` | D | has no `--json-diag` | has it |
| `case:report_that_has_no_place` | D | the same | |
| `case:report_writes_over_reports_only` | D | the same | |
| `case:index_of_windows_objects_for_arm` | D | can't read them | has their symbols |
| `case:index_of_macos_objects_among_others` | D | doesn't know them | has their symbols |
| `case:script_makes_a_thin_archive` | D | doesn't know `CREATETHIN` | knows it |
| `case:format_coff_has_a_name_once` | D | has no `--format` | has it |
| `case:other_kinds_without_symbols` | D | the same | |
| `case:option_of_aix` | D | refuses `-X32_64`, though its manual says that it's ignored | ignores it |
| `case:messages_as_json` | D | has no `--json-diag` | has it |
| `case:list_as_json` | D | has no `--json` | has it |
| `case:list_as_json_of_every_kind` | D | the same | |
| `case:list_as_json_of_a_thin_archive` | D | the same | |
| `case:list_as_json_of_some_members` | D | the same | |
| `case:check_of_right_archives` | D | has no `--check` | has it |
| `case:check_finds_what_is_wrong` | D | the same | |
| `case:check_compares_the_index_with_the_members` | D | the same | |
| `case:check_of_a_thin_archive` | D | the same | |
| `case:check_of_an_index_for_code_of_gcc` | D | the same | |
| `case:check_of_an_index_for_code_of_clang` | D | the same | |
| `case:index_whose_names_are_all_the_same_text` | D | has no `--json` | has it |
| `case:check_goes_on` | D | the same | |
| `case:check_of_assembly_that_nobody_can_read` | D | has no `--check` | has it |
| `case:script_with_other_characters` | C | prints tabs, quotes and all that isn't ASCII, and takes them for spaces | takes tabs for spaces and all others for a part of the name |
| `case:table_whose_last_row_ends_in_a_slash` | C | takes the slash for a part of the name, if the newline behind it is missing | ends the name there |
| `case:script_lists_by_the_name_of_the_archive` | C | names its temporary file in the first line of `LIST` | names the archive |
| `case:script_without_a_last_newline` | C | says that the last line is a mistake, and does it | does it |
| `case:script_extracts_a_new_file` | D | can't extract what a script has just added | extracts it |
| `case:script_with_files_called_like_commands` | D | takes such a name for a command, wherever it stands | takes it for a name |
| `case:script_in_mixed_letters` | D | knows commands in large or in small letters | in any |
| `case:format_gnu` | D | has no `--format` | has it |
| `case:format_bsd` | D | the same | |
| `case:format_bsd_without_objects` | D | the same | |
| `case:format_darwin` | D | the same | |
| `case:format_darwin_without_objects` | D | the same | |
| `case:format_coff` | D | the same | |
| `case:index_with_64_bits_of_other_kinds` | D | the same | |
| `case:index_with_64_bits` | D | has no `SYM64_THRESHOLD` | has it |
| `case:format_coff_lists_weak_names` | D | has no `--format` | has it |
| `case:format_coff_for_arm64ec` | D | the same | |
| `case:format_coff_for_arm64ec_lists_imports_twice` | D | the same | |
| `case:format_coff_for_arm64ec_goes_by_the_triple_of_llvms_code` | D | the same | |
| `case:members_called_like_the_index_of_the_bsds` | D | the same | |
| `case:modes_of_files_in_other_kinds` | D | the same | |
| `case:objects_of_macos_among_others_of_the_bsds` | D | the same | |
| `case:index_of_nothing_in_other_kinds` | D | the same | |
| `case:changing_a_wide_archive_for_arm64ec` | D | the same | |
| `case:script_opens_an_archive_without_members` | D | the same | |
| `case:weak_names_of_windows_in_other_kinds` | D | the same | |
| `case:format_coff_without_an_index` | D | has no `--format` | has it |
| `case:format_of_an_archive_that_is_there` | D | has no `--format` | has it |
| `case:only_the_usual_kind_is_thin` | D | the same | |
| `case:dates_of_equal_names_for_macos` | D | the same | |
| `case:objects_of_macos_get_their_own_kind` | D | can't read them | makes the kind that macOS reads |
| `case:adding_the_members_of_an_archive` | D | has no `L` | has it |
| `case:members_of_an_archive_at_a_place` | D | the same | |
| `case:members_of_a_thin_archive_with_L` | D | the same | |
| `case:adding_the_members_with_their_own_fields` | D | the same | |

Five more that no case can show: an archive is replaced in one step, wherever that's possible (A, §6; `AT-15`). Several `npkar`s at one archive wait for each other (A, §6; `AT-15`). An owner above 999,999 is stored as 0, and not as the first six of its digits (A, doc 01 §1; a unit test of `WP-18`). Messages have other words, and a script gets no prompt on a terminal. And 10,000 members don't take long (`AT-20`).

## 10. Messages

```
npkar: NPKAR-ARC-004 [Error] libx.a: member at 1234: damaged header: its size isn't a number
npkar: NPKAR-FILE-006 [Note] creating libx.a
```

The code, the severity, the archive or file, then the place in it if there is one. Warnings and errors go to standard error, after what's on standard output has been written. `--json-diag` writes a `DiagnosticReportV1` there instead of the text; `--json-diag=FILE` writes it to a file as well. Each code is one row of `src/contracts/diag_catalog.npk`, with just this text; what stands in brackets is for the reader here. Details follow behind a colon:

| Code | Severity | Text |
| :--- | :--- | :--- |
| `NPKAR-CLI-001` | Fatal | no operation given |
| `NPKAR-CLI-002` | Fatal | two operations given |
| `NPKAR-CLI-003` | Fatal | unknown option |
| `NPKAR-CLI-004` | Fatal | no archive given |
| `NPKAR-CLI-005` | Fatal | this modifier doesn't go with this operation |
| `NPKAR-CLI-006` | Fatal | a word is missing (PLACE, NUMBER, the value of an option) |
| `NPKAR-CLI-007` | Fatal | NUMBER must be a number from 1 |
| `NPKAR-CLI-008` | Fatal | unknown kind of archive |
| `NPKAR-CLI-009` | Fatal | too many files of words, or one that names itself |
| `NPKAR-CLI-010` | Warning | `` `u' can't tell what's newer `` |
| `NPKAR-FILE-001` | Fatal | can't be read |
| `NPKAR-FILE-002` | Fatal | can't be written |
| `NPKAR-FILE-003` | Fatal | is a directory, or nothing that can be a member |
| `NPKAR-FILE-004` | Fatal | was changed while it was read |
| `NPKAR-FILE-005` | Fatal | the archive isn't there |
| `NPKAR-FILE-006` | Note | creating (and the archive's name) |
| `NPKAR-FILE-007` | Fatal | couldn't be filled anew; the finished copy is at (and its path) |
| `NPKAR-FILE-008` | Warning | was locked by another program for half a minute, and npkar went on without waiting for it |
| `NPKAR-ARC-001` | Error | is no archive |
| `NPKAR-ARC-002` | Error | is an archive of a kind that isn't supported |
| `NPKAR-ARC-003` | Error | ends inside a member or its header |
| `NPKAR-ARC-004` | Error | damaged header |
| `NPKAR-ARC-005` | Warning | no member of this name |
| `NPKAR-ARC-006` | Error | no member of this name to move |
| `NPKAR-ARC-007` | Error | can't change between thin and ordinary |
| `NPKAR-ARC-008` | Warning | a field of the header is no number |
| `NPKAR-ARC-009` | Error | contains itself |
| `NPKAR-ARC-010` | Error | a number doesn't fit into its field |
| `NPKAR-ARC-011` | Error | too many members for this kind |
| `NPKAR-ARC-012` | Error | is thin and stays so, and `--format` names another kind |
| `NPKAR-ARC-013` | Error | members of a thin archive can't be extracted |
| `NPKAR-ARC-014` | Warning | the name was cut to its last part |
| `NPKAR-ARC-015` | Error | nothing is left of the member's name |
| `NPKAR-ARC-016` | Error | `--check` found a fault |
| `NPKAR-ARC-017` | Warning | the owner or group doesn't fit into its field and is stored as 0 |
| `NPKAR-ARC-018` | Error | has no index |
| `NPKAR-ARC-019` | Error | is called like an index, and would be taken for one if none is in front of it |
| `NPKAR-ARC-020` | Warning | is a special member that only Microsoft's tools can make, and it's left out |
| `NPKAR-OBJ-001` | Warning | holds assembly with macros or conditions, so the index may lack symbols, or have some that aren't there |
| `NPKAR-SCR-001` | Error | unknown command |
| `NPKAR-SCR-002` | Error | a name is missing, or a bracket |
| `NPKAR-SCR-003` | Error | no archive is open |
| `NPKAR-SCR-004` | Error | no member of this name |
| `NPKAR-SCR-005` | Warning | not a member yet, and added |
| `NPKAR-SCR-006` | Error | a name too many, or a bracket |
| `NPKAR-GEN-001` | Fatal | a defect of `npkar`, or no memory |

The severity gives the exit code: Error 1, Fatal 2, `NPKAR-GEN-001` 3; the highest reported code but for 1, which counts before 2.
