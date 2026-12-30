# Differences from GNU ar and llvm-ar

npkar does what GNU `ar` 2.46 does: the same archives, byte for byte, the same on standard output, and success or failure in the same cases. That was tried with 377 cases, 100,000 random jobs and the 2,300 libraries of two machines. Its messages have words of its own. This page lists where it does something else, and there are four reasons for that:

- GNU `ar` [loses or damages something](#what-gnu-ar-loses);
- it [calls a failure a success, or never ends](#what-gnu-ar-calls-a-success);
- it [misreads an archive or an object](#what-gnu-ar-misreads) that others can read;
- it [can't do something at all](#what-gnu-ar-cant-do).

Nearly every row names a case in [tests/cases](../tests/cases) that shows both. `python3 tests/cases/run.py --tool gnu NAME` tries it with GNU `ar`, which has to behave as the row says, so these can't go stale. Three rows name a [gate](TESTING.md#the-gates) instead, a larger test that shows what npkar does; what GNU `ar` does there was tried by hand.

- [What you'll notice](#what-youll-notice)
- [What GNU ar loses](#what-gnu-ar-loses)
- [What GNU ar calls a success](#what-gnu-ar-calls-a-success)
- [What GNU ar misreads](#what-gnu-ar-misreads)
- [What GNU ar can't do](#what-gnu-ar-cant-do)
- [What npkar lacks](#what-npkar-lacks)
- [Beside llvm-ar](#beside-llvm-ar)

## What you'll notice

In a build that works, nothing. Else, these:

- **A build that seemed to work fails.** npkar says so if an archive is cut off, a table can't be written, or `ranlib` gets an option that it doesn't know. The message has a [code](DIAGNOSTICS.md) and the name of the file.
- **Messages have other words**, and exit codes may be 2 where GNU `ar` has 1 or 9. A script that asks whether the exit code is 0 works as before.
- **The archive is replaced, not written over.** So whoever has it open sees the old one to the end. A name that's a symbolic link stays one, and an archive with a second name is filled anew, so that both names see the change.
- **Several npkars at one archive wait for each other**, and no object is lost when `make -j` adds them one by one. If the archive is locked and nothing happens to it for half a minute, npkar goes on with a warning.
- **A file `.npkar-PID-N` beside an archive** is what's left if npkar was killed at the very end. The archive is whole, and the file can be deleted.

## What GNU ar loses

| When | GNU `ar` | npkar | Case |
| :--- | :--- | :--- | :--- |
| the disk is full, or somebody presses Ctrl-C, while the old archive is written over | leaves half of the new one | leaves the old one | gate `stopping` |
| several archivers change one archive at once | keeps the members of the last one | keeps all | gate `stopping` |
| an owner has a number above 999,999, with `U` | stores the first six digits | stores 0, with a warning | gate `units` |
| `x` finds a file that it can't write to | removes the file | leaves it alone | `extracting_over_a_protected_file` |
| `x` finds a member called like the archive | puts it in the archive's place | error | `extracting_over_the_archive_itself` |
| `x` fails half way, and the file is a link | removes the link, and leaves half of the member in the file that it led to | empties the file and leaves the link | `half_a_file_behind_a_link` |
| an archive of the BSDs is changed | writes one that it can't read any more | keeps its kind | `changing_an_archive_of_the_bsds`, `changing_names_of_the_bsds` |
| one of macOS is changed | the same | keeps its kind | `changing_an_archive_of_macos` |
| one of Windows is changed | drops the second index, which Windows's linker goes by | keeps its kind | `changing_an_archive_of_windows` |
| `N` gets `1x`, or a number above 4 billion | takes 1, and deletes a member that nobody named | error, or no such member | `number_that_is_only_partly_one` |
| `ra PLACE` replaces PLACE itself, or the member right after it | drops the new file, and says that it's in | replaces it | `replacing_the_place_itself` |
| `r` gets two files of one name, the first without a directory | drops the second one, or moves its member | replaces both in their places | `replacing_two_of_one_name` |
| `r` gets three files of one path for a thin archive that has two of them | drops the third one | adds it | `replacing_two_and_adding_one_of_one_path` |
| an archive of the BSDs or Windows has whole paths for names, and is changed | cuts them, and two members may have one name then | keeps them | `paths_in_other_kinds_are_kept` |
| an archive with code for ARM64EC is changed | drops all indexes but the usual one, and no linker finds that code any more | makes them anew | `changing_an_archive_for_arm64ec` |
| a name has exactly 15 bytes and a space in it | ends it there when it's read again, and damages the archive with the next change | reads all of it | `name_of_15_bytes_with_a_space` |
| a file is called `__.SYMDEF`, `#1/5` or the like | writes an archive that it can't read, or loses the name | stores it so that it can be read | `names_that_look_like_something_else` |
| a path from `P` has a newline after a slash | stores it, and reads only what's before it | stores its last part, with a warning, or refuses it for a thin archive | `path_with_a_newline_behind_a_slash` |
| `/dev/stdin` is added and is a pipe | adds an empty member | error | `pipe_on_standard_input_is_no_member` |
| `T` stands with `d`, `m`, `s` or `ts`, and the archive is an ordinary one | makes a thin one of it, and throws all contents away | error | `T_changes_no_ordinary_archive`, `T_with_ts_changes_no_ordinary_archive` |
| `DIRECTORY` in a script names an archive or an object as the file for the table | writes the table over it | error | `script_with_a_directory_over_an_archive` |
| an archive goes into a thin one, and its place there has too many digits | writes over the next field, and can't read the archive again | error | `thin_archive_with_numbers_that_dont_fit` |
| a thin archive is given by its path from the root | stores paths under which it can't find the files | stores the right ones | `thin_archive_by_its_whole_path` |
| an archive goes into a thin one, and one of its files is gone | leaves the member out, and succeeds | error | `opened_archive_whose_file_is_gone` |
| an archive goes into a thin one twice | drops what's between or after them with the next change | keeps all | `archive_twice_in_a_thin_archive` |
| `l` stands with a thin archive | stores the path of a file that it has just removed | error | `dependencies_of_a_thin_archive` |
| a script opens a thin archive | makes an ordinary one of it | keeps it thin | `script_keeps_a_thin_archive_thin` |
| a script replaces members of one name that stand side by side | drops all but the first | replaces each | `script_replaces_neighbours` |

## What GNU ar calls a success

| When | GNU `ar` | npkar | Case |
| :--- | :--- | :--- | :--- |
| an archive ends inside a header | ignores the rest | error | `header_that_is_cut_off` |
| a member is longer than the file | prints what there is | error | `member_longer_than_the_file` |
| the size of a member is no number | takes the digits in front | error | `size_that_is_no_number` |
| a long name isn't in the table | shows an empty one | error | `long_name_without_a_table` |
| the output of `t` or `v` can't be written | says nothing | error | `table_that_cant_be_written`, `names_with_v_that_cant_be_written` |
| `ranlib` gets an option that it doesn't know | goes on | error | `ranlib_with_an_unknown_option` |
| a new archive gets itself as a member | takes the empty file that it has just made | error | `new_archive_in_itself` |
| a damaged archive goes into a thin one | puts its name in | error | `opened_archive_that_is_damaged` |
| an archive of Windows has special members that only Microsoft's tools make, and is changed | drops them | drops them, with a warning | `other_special_members_of_windows` |
| many headers have one name without an end | asks for more memory than there is | error | `name_without_an_end` |
| `SOURCE_DATE_EPOCH` is too large for a header | cuts off its last digits | error | `dates_of_the_environment_that_dont_fit` |
| the only operation is `-` | waits for a script, for ever | error | `dash_alone` |
| the archive is a named pipe | waits for somebody to write or read, for ever | error | `pipe_in_the_place_of_a_file`, `script_makes_no_file_of_a_pipe` |
| `x` finds a named pipe in the place of a file | waits for somebody to read, for ever | error | `extracting_into_a_pipe` |
| an object is damaged, or only looks like one | makes an index for it, and may print a plugin's complaint on standard output | takes it for a file | `broken_object_is_just_a_file`, `windows_objects_with_odd_headers` |
| a script has a mistake | goes on, and writes the archive | stops with an error | `script_with_a_mistake`, `script_with_a_name_too_many` |
| a script can't save, or can't write a table | says so, or prints the table elsewhere, and succeeds | error | `script_that_cant_save`, `script_with_a_directory_that_cant_be_written` |
| a script adds a library twice, or names a member twice in the list of `ADDLIB` | never ends | adds both, or the next member of that name | `script_adds_a_library_and_a_part_of_it`, `script_adds_members_of_one_name` |
| a script ends | leaves temporary files | leaves none | `script_leaves_nothing_behind` |

## What GNU ar misreads

| When | GNU `ar` | npkar | Case |
| :--- | :--- | :--- | :--- |
| a header has a path, from `P` | cuts it at the first slash | reads all of it | `full_paths_are_read_again` |
| a long name has a backslash in it | takes that for a slash | reads it as it is | `long_name_with_a_backslash` |
| one has a newline in it | ends there | reads all of it | `long_name_with_a_newline` |
| the same in an archive of Windows, after a slash | ends there | reads all of it | `windows_name_with_a_newline_behind_a_slash` |
| a long name is cut to its last part | leaves digits of the number that stood there behind it | leaves none, and knows such names | `names_with_digits_left_behind` |
| a name without a slash after it has a space | ends there | cuts only the spaces at the end | `names_without_a_slash` |
| an archive of the BSDs is listed | shows `__.SYMDEF` as a member | knows that it's the index | `index_of_the_bsds_is_no_member` |
| two fields of a header touch each other | reads one number | reads both | `fields_that_are_full` |
| a field has other characters in it, or none | takes the digits in front, or those of the next field | 0, with a warning if there are others | `fields_with_other_characters`, `empty_fields` |
| the index is damaged | refuses the archive | reads the members, and makes a new index with the next change | `damaged_index_leaves_the_members_readable` |
| a file of a thin archive is gone | refuses the archive | lists all, prints what's there, and can delete the member | `thin_member_whose_file_is_gone`, `thin_archive_prints_what_is_there` |
| a file of a thin archive has another size now | cuts it, or refuses it | prints it as it is | `thin_member_is_printed_as_it_is_now` |
| an archive in a thin one has changed | refuses the thin one | lists it, with the place for the name | `thin_member_in_an_archive_that_has_changed` |
| `ld -r` has joined an object with LLVM's own code and others | lists the names of one part, or none | lists all | `index_of_joined_objects_with_llvms_code` |
| `ld.lld -r` has joined objects with GCC's own code and others | lists the names in GCC's code | lists all | `index_of_objects_joined_by_lld` |
| an import library gets an index | lists names of sections too | lists what a program can use | `index_of_an_import_library` |
| a member is an S-record or Intel hex | makes an index for it | takes it for a file | `text_that_a_loader_reads_is_a_file` |
| a script has tabs, quotes or letters beyond ASCII in a name | prints them, and takes them for spaces | takes tabs for spaces, and the others for a part of the name | `script_with_other_characters` |
| the last name in the table of long names lacks its newline | takes the slash for a part of the name | ends it at the slash | `table_whose_last_row_ends_in_a_slash` |
| a script says `LIST` | names its temporary file and not the archive | names the archive | `script_lists_by_the_name_of_the_archive` |
| a script's last line has no newline | calls it a mistake, and does it | does it | `script_without_a_last_newline` |

## What GNU ar can't do

- **Other kinds of archives**, with [`--format`](FORMATS.md). They're those of `llvm-ar`, byte for byte. A new archive whose first member is an object of macOS gets the kind of macOS by itself, since GNU `ar` makes one there that no linker takes.
- **Symbols of all objects**: Mach-O, and COFF for ARM, also in archives with ELF objects. `--target` with any name does no harm.
- **`L`**: adding the members of archives and not the archives.
- **[`t --json`](OPTIONS.md#as-json), [`--check`](OPTIONS.md#checking) and [`--json-diag`](DIAGNOSTICS.md#the-json-report).**
- **`@FILE` from a pipe**, as in `npkar rc x.a @<(find . -name '*.o')`.
- **Scripts**: `CREATETHIN`, extracting what the script has just added, files called like a command, and commands in mixed letters.
- **`-X32_64`**, which its manual calls ignored, is ignored.

## What npkar lacks

- **Archives of AIX** (`<bigaf>`) aren't read or written. They're refused by name.
- **WebAssembly** objects are members like any file, without symbols in the index, as with GNU `ar`. `wasm-ld` 20 looks into the members itself then, and makes the same program.
- **Plugins** aren't loaded. The code of GCC and LLVM for link-time optimization is read without them, that of GCC 15 and of LLVM up to 22, as far as it was tried. If a later version changes the format, its objects count as files, without symbols.
- **A prompt** for scripts that are typed at a terminal. The script is read to its end first.
- **Symbols from assembly in LLVM's code**, if macros or conditions make them. A [warning](DIAGNOSTICS.md) says so.
- **The old dates of summer time** when `TZ` names one without saying when it begins, as in `CET-1CEST`. The C library then takes those that America had in that year, and npkar takes those since 2007 for all years. `tv` may be off by an hour for members from before that. Zones by their names, such as `Europe/Berlin`, are right for every year.
- **Other systems** than Linux on x86-64 to run on. The archives and objects may be for any.

## Beside llvm-ar

For archives of the BSDs, macOS and Windows, npkar makes the bytes that `llvm-ar` 20.1.8 makes. For the usual kind it follows GNU `ar` where the two don't agree. That's in many small things; these are the ones that you're most likely to meet:

- A name that `t`, `p` or `x` doesn't find is a warning, and `llvm-ar` calls it an error.
- Several files with `ra PLACE` get in one by one, each right after PLACE, and so in the opposite order.
- For a thin archive, `t PATH` compares the last part of the path, and only with `P` all of it.
- An archive that's a link, or has a second name, stays one file. `llvm-ar` puts another file in the place of the one name.
- `f`, most commands of scripts and the names after `ADDLIB` are there.
- `--format=bigarchive`, `--rsp-quoting` and `-X` with other values aren't.
