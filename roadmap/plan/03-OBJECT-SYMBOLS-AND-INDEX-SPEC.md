# 03 — Which Symbols Are in an Index

## 1. The question

For a range of bytes, `PORT-05` answers: is this an object, and which names does it offer to a linker, in which order? Everything else in it is of no interest. It has to answer for any bytes, also damaged ones:

- **What isn't an object of a known kind** is a file. That's no error (`case:no_index_without_objects`). S-records and Intel hex are files (`case:text_that_a_loader_reads_is_a_file`).
- **What begins like an object but can't be read** is a file too (`case:broken_object_is_just_a_file`). Every place and length is checked against the range before it's used, also sums. One that's wrong ends the reading, and the names found so far are dropped.
- **An object without symbols** is an object, so the archive gets an index (`case:index_of_a_stripped_object`).
- **An archive** isn't opened (`case:archive_in_an_ordinary_archive_is_a_member`), but for thin ones and `L`.

The order is that of the object's own table. Nothing is sorted but the second index of Windows (doc 01 §6.3). A name may come twice.

| First bytes | Kind | § |
| :--- | :--- | :---: |
| `7F 45 4C 46` | ELF | 2 |
| `42 43 C0 DE`, or `DE C0 17 0B` around it | LLVM's bitcode | 5 |
| `FE ED FA CE`, `FE ED FA CF` and both turned round | Mach-O | 6 |
| `00 00 FF FF` with version 0 | short import object | 7 |
| `00 00 FF FF` with version 2 or more and the class ID of `/bigobj` | COFF with many sections | 7 |
| two bytes with a processor of the list in §7, and a table of sections that fits | COFF | 7 |

COFF has no magic, so it comes last, and its header has to make sense: the table of symbols and the sections lie within the range, and the optional header is empty.

## 2. ELF

32 and 64 bits, both byte orders, any processor (`case:index_of_other_processors`), and relocatable, executable or shared alike.

- The table is the first section of type `SHT_SYMTAB`; its names are in the section that `sh_link` says. `.dynsym` isn't looked at.
- `e_shnum` 0 means that the number of sections is in `sh_size` of section 0. The section's number of a symbol isn't needed beyond the special ones, so `SHT_SYMTAB_SHNDX` isn't read.
- **In the index**: every symbol whose binding is `STB_GLOBAL`, `STB_WEAK` or `STB_GNU_UNIQUE` and whose section isn't `SHN_UNDEF`, and a common one with any binding. So weak, unique, common and absolute ones, whatever their type and visibility (`case:index_of_every_kind_of_symbol`). A name with a version, `g2@@V1`, stays as it is. An empty name is a name.
- What's checked is what GNU `ar` checks: the version in the header is 1, the file is no core file, the headers of the sections and the rows of the table have their size, `sh_link` leads to a table of texts, and both tables and all names lie within the object. A program may have no sections, an object may not. A section that's of no interest here may be wrong (`case:index_of_objects_with_odd_headers`).
- If the object has GCC's own code, or LLVM's in a section `.llvm.lto`, §4 or §5 decides instead.

## 3. What decides when there's more than one table

GCC's list, then LLVM's bitcode, then the table of the object (`case:index_of_gccs_code_beside_machine_code`, `case:index_of_llvms_code_beside_machine_code`). LLVM's stands in a section `.llvm.lto`, whatever its type. GNU `ar` gets there through the plugins of GCC and LLVM, which Ubuntu installs. `npkar` needs no plugin and gives the same names.

**After `ld -r`** an object may have parts of several. The objects without GCC's code are joined into one, which stands whole in a section `.gnu_object_only` of the type `6FFFFFF9`: its names come behind those of GCC's lists, also if they're there already (`case:index_of_joined_objects_with_gccs_code`). Bitcode of several objects stands one behind the other in one section, which nobody reads, or is that of one of them. So if the object names more than one source (`STT_FILE`), its own table counts, and that also if the bitcode can't be read. If GCC's lists are there too, their names come first, and then those of the table that they don't define. The same holds if there's no `.gnu_object_only` but more sources than lists: another linker than GNU's has joined it (`case:index_of_objects_joined_by_lld`, `case:index_of_joined_objects_with_llvms_code`).

## 4. GCC's own code

An object of `gcc -flto` has sections `.gnu.lto_.symtab.ID` (`case:index_of_gccs_own_code`). `../npkld/src/input/gcc_code.npk` reads them, and this can be taken from there. An entry is: the name and a 0; the COMDAT group and a 0; the kind in one byte; the visibility in one byte; the size in 8; the number of the symbol in 4.

In the index are kinds 0 (defined), 1 (weak) and 4 (common), and not 2 and 3 (undefined). The order is that of the list. Assembly outside of functions isn't in the list, and so its symbols are in no index, as with GNU `ar`.

With `-gz`, `-gz=zstd` and the assembler's `--compress-debug-sections` GCC 15.2 packs other sections, but not this one. If one is packed all the same (`SHF_COMPRESSED`), it's skipped, and the table of the object counts. An object may have several lists, as after `ld -r`; all count, in the order of the sections. If there are at least two sections of symbols, a name counts once, where it stands first, and it's enough that one of the lists defines it (`case:index_of_several_lists_of_gcc`). GCC 15.2 always writes a second one, `.gnu.lto_.ext_symtab.ID`, whose contents don't matter here. In a single list each entry counts. Zeros may fill a list up. All lists together can't be longer than the object. One that doesn't end with an entry, or has a kind above 4 or an empty name, makes a file of the object.

In an object of Windows the sections have the same names, as `/N` in their headers, and the same holds (`case:index_of_gccs_code_for_windows`, `case:index_of_joined_windows_objects_with_gccs_code`). A list that makes no sense is passed over there, and the object's own table counts.

## 5. LLVM's bitcode

What's described publicly is enough: the *LLVM Bitcode File Format* has the stream of blocks and abbreviations, the module block with its records, and the table of strings.

1. If the file begins with the wrapper's magic, its header says where the bitcode is.
2. Walk over the top-level blocks. Remember `MODULE_BLOCK` (8) and `STRTAB_BLOCK` (23). Skip others by their length.
3. In the module block, read the records with abbreviations, and skip inner blocks, `BLOCKINFO` among them, which has forms only for those: `VERSION`, `TRIPLE`, `DATALAYOUT`, `ASM`, `GLOBALVAR`, `FUNCTION`, `ALIAS`, `IFUNC`.
4. **In the index**: what's no declaration and whose linkage isn't internal or private, `available_externally` counting as a declaration. The order is functions, variables, aliases, ifuncs, each in the order of its records (`case:index_of_llvms_own_code`), and then the symbols of the assembly (`case:index_of_assembly_in_llvms_code`, `case:index_of_more_assembly_in_llvms_code`).
5. **Names** as the machine has them: the `m:` of the data layout says what's in front (`_` for `o` and `x`, nothing for `e` and `w`), and a name that begins with the byte 1 stands as it is, without that byte. Names that begin with `llvm.` are left out. A function that's called in one of three ways on x86 has the bytes of its arguments behind its name: `f@@16` with `vectorcall` (80), and for i686 Windows `_f@16` with `stdcall` (64) and `@f@16` with `fastcall` (65). Each argument is filled up to the size of a pointer, a structure with `byval` counts as a whole, and a place for the result (`sret`) doesn't. If more arguments may follow, there's no number. Windows's names of C++, which begin with `?`, stay as they are (`case:index_of_functions_that_say_how_theyre_called`, and random functions in `tests/symbols.py`).
6. **Assembly.** Reading it all would take an assembler. What plain text defines is found: a name that a `.globl`, `.global` or `.weak` names, and that's defined somewhere, by a label, `NAME = `, `.set`, `.equ`, `.equiv`, `.comm` or `.zerofill`. `.symver` adds the name with its version if the plain one is offered, by the text or the module, and once; `@@@` in it stands for `@@` (`case:index_of_versions_in_llvms_code`). Directives may have large letters, and behind an `.end` that stands alone nothing counts; on MIPS `.end NAME` ends a function. Which characters begin a comment and end a statement depends on the processor in the module's triple: `#` and `;` for most, `@` and `;` for ARM, `;` and `%%` for ARM64 of Apple's systems, `!` for SPARC, and `{` and `}` end one on Hexagon; for AArch64 `#` stands in front of numbers, and only `//` and `/*` begin comments, as for all (`case:index_of_assembly_for_other_processors`, and random texts in `tests/symbols.py`). If there's a macro, a conditional, a repetition or an `.include`, the warning `NPKAR-OBJ-001` says that names may be missing, or be there for nothing. The names come in the order in which the text speaks of them. LLVM has them in that of a hash table of its own, and so has GNU `ar` (doc 05 §7).
7. **It has to make sense**: the version of the module is 2 or more, as since 2017; the stream has whole words; behind the table of names there's nothing but blocks, or less than 8 bytes; no name has a 0 in it. Else it's a file.

A file may have several modules (`-fsplit-lto-unit`), with one table of names behind all or one behind each (`case:index_of_modules_with_a_table_each`); all count, in their order.

## 6. Mach-O

32 and 64 bits, both byte orders. Of the load commands, `LC_SYMTAB` (2) says where the symbols and their names are.

**In the index**: a symbol whose type has `N_EXT` (`01`), no bit of `N_STAB` (`E0`), and isn't undefined (`N_TYPE`, `0E`, is 0) unless it has a value, when it's common. Those with `N_PEXT` (`10`) are in it too (`case:objects_of_macos_get_their_own_kind`, `case:index_of_macos_objects_among_others`).

The load commands have to lie within the size that the header gives them, each with at least 8 bytes, and both tables within the object. A command behind `LC_SYMTAB` isn't read.

A file for several processors (`CA FE BA BE`) isn't an object; `llvm-ar` gives it no index either.

## 7. COFF

- **The usual form**: header of 20 bytes, table of symbols with 18 bytes each and the names behind it, whose first four bytes are their length. `/bigobj` has a header of 56 bytes and symbols of 20. Auxiliary records are skipped, by the number in the symbol before them.
- **Processors** (`IMAGE_FILE_MACHINE_*`): `014C` (i386), `8664` (x86-64), `01C0`, `01C2` and `01C4` (ARM), `AA64`, `A641` and `A64E` (ARM64 and its forms). GNU `ar` for Linux reads the first two only (`case:index_of_windows_objects_for_arm`). 0, "unknown", isn't one: GNU `ar` takes such an object for a file too, and only `llvm-ar` doesn't.
- **In the index of the usual kind of archive**: storage class external (2) or weak external (105), with a section or a value that isn't 0; those without a section are common (`case:index_of_windows_objects`, `case:index_of_weak_windows_symbols`, `case:index_of_windows_objects_with_many_sections`). A number beyond the last section counts as 0, unless it's one of the negative ones, for absolute symbols and debuggers.
- **In the index of the kinds of Windows, the BSDs and macOS**: external symbols by the same rule, and weak ones whatever their section, as with `llvm-ar` (`case:format_coff_lists_weak_names`, `case:weak_names_of_windows_in_other_kinds`). If a record stands behind a weak one, it has to say `IMAGE_WEAK_EXTERN_SEARCH_ALIAS` (3); ARM64EC has others with 4 for second names.
- **A program or a DLL** has the same header behind `MZ`, some more and `PE`, and its symbols count like an object's (`case:index_of_programs_of_windows`).
- **It has to make sense** (`case:windows_objects_with_odd_headers`): the optional header is empty, or one of 224 or 240 bytes with its magic, as `ld -r` leaves it, the headers of the sections and the table of symbols lie within the object, the length in front of the names is at least 4 and no more than there is, and so does every name. If the file ends behind the symbols, or that length is 0, as in what `llvm-cvtres` makes of resources, there are no long names (`case:index_of_resources_of_windows`).
- **A short import object** has `__imp_NAME`, and unless it's for data, NAME as well. NAME is the stored name as it stands, whatever its type (`case:index_of_an_import_library`). For ARM64EC the stored name may be `#f` or have `$$h` in it, which stand for the plain name: there are `__imp_PLAIN`, `PLAIN`, `__imp_aux_PLAIN` and the stored one then, and for data only the first.

## 8. How the index is made

`layout/index` takes the symbols of all entries that are objects, in order. Names are written as often as they come, but for the kind of Windows (doc 01 §6.3). The sizes follow from the number of symbols and the length of their names, before any place is known (doc 01 §3, §4). A member of an old archive is read like a new file: an index that's there is never believed.
