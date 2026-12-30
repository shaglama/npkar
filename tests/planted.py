#!/usr/bin/env python3
"""Gate `planted` (AT-09, plan doc 04 §8): the tests find mistakes that somebody could make in npkar.

    planted.py [--some] [-j N] [WORD or NUMBER...]

Puts one fault at a time into a copy of the source, builds npkar there, and runs the gate that should find
it. With words, only faults in files that have one in their name; with numbers, only these. `--some` takes
every so many-th, some twenty in all, for CI.

Each package of the plan adds the faults that its own code could have. The gates `units`, `contracts`, `nikos` and
`proofs` bring their own.
"""
import argparse
import concurrent.futures
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOME = 20
GATES = {
    "cases": [sys.executable, "tests/cases/run.py", "-j", "4"],
    "thin": [sys.executable, "tests/thin/run.py"],
    "zones": [sys.executable, "tests/zones.py", "--zones", "60", "-j", "4"],
    "symbols": [sys.executable, "tests/symbols.py", "--random", "1000"],
    "malformed": [sys.executable, "tests/malformed.py", "2000", "-j", "4"],
    "stopping": [sys.executable, "tests/stopping.py", "-j", "4"],
    "diff": [sys.executable, "tests/diff_ar.py", "300", "-j", "4"],
    "repeat": [sys.executable, "tests/repeat.py", "100", "-j", "4"],
    "reports": [sys.executable, "tests/reports.py", "500", "-j", "4", "--without-system"],
    "links": [sys.executable, "tests/links.py", "--without-npkld"],
    "real": [sys.executable, "tests/real.py", "--most", "20", "-j", "4"],
    "rung1": [sys.executable, "tests/trophies/rung1_itself.py"],
    "rung2": [sys.executable, "tests/trophies/rung2_libraries.py", "zlib", "lua"],
    "rung5": [sys.executable, "tests/trophies/rung5_other_systems.py"],
    "speed": [sys.executable, "tests/speed.py", "--rounds", "1"],
}

# the gate that has to find it, the file below src/, what's there, what's put in its place
FAULTS = [
    # WP-03
    ("cases", "driver/cli.npk", "&& s.opts.operation != Operation.Script) { pass raw wrong(s, CLI_TWO, \"\"); }", "&& false) { }"),
    ("cases", "driver/messages.npk", "s.exit_code = raw worse_exit(s.exit_code, raw diag_exit(d.code));", ""),
    ("cases", "driver/messages.npk", "if (!behind && d.file.i != 0i64) { drop put(o, raw name_text(s, d.file)); drop put(o, \": \"); }", ""),
    ("cases", "objects/elf.npk", "&& (binding == STB_GLOBAL ||", "&& (true || binding == STB_GLOBAL ||"),
    ("cases", "objects/elf.npk", "pass section != SHN_UNDEF &&", "pass"),
    ("cases", "objects/elf.npk", "if (f.table.type == 0i64) { pass true; }", "if (f.table.type == 0i64) { pass false; }"),
    ("cases", "edit/add.npk", "if (type == TYPE_DIRECTORY || type == TYPE_PIPE)", "if (type == TYPE_PIPE)"),
    ("cases", "edit/add.npk", "is (s.opts.whole_paths) : path : raw last_part(s, path)", "path"),
    ("cases", "edit/add.npk", "&& e.source.i == 0i64) { pass false; }", "&& e.source.i == 0i64) { continue; }"),
    ("thin", "layout/name_places.npk", "p.table_len = p.table_len + len + t.row_end;", "p.table_len = p.table_len + len;"),
    ("thin", "layout/places.npk", "if (y.names.table_len > 0i64) { at = raw place_after(at, y.names.table_len); }", ""),
    ("cases", "layout/index.npk", "x.names_len = x.names_len + (raw name_len(s, name)) + 1i64;", "x.names_len = x.names_len + (raw name_len(s, name));"),
    ("thin", "layout/index.npk", "put_bytes_of(o, s.places[x.symbols[i].entry].header, number, true)", "put_bytes_of(o, s.places[x.symbols[i].entry].contents, number, true)"),
    ("cases", "layout/index.npk", "pass raw put_zeros(o, x.len - ((number * (x.symbols.count + 1i64)) +", "pass raw put_zeros(o, 0i64 * ((number * (x.symbols.count + 1i64)) +"),
    ("cases", "emit/writer.npk", "while (fill > 0i64) decreases fill { drop put_byte(o, 10u8); fill = fill - 1i64; }", ""),
    ("cases", "emit/writer.npk", "if (len > at) { drop put_byte(o, 10u8); }", "if (len > at) { drop put_byte(o, 0u8); }"),
    ("cases", "emit/header.npk", "drop put_field(o, group, GROUP_WIDTH);\n    drop put_octal(o, mode);", "drop put_field(o, group, GROUP_WIDTH);\n    drop put_number(o, mode, 0i64);"),
    ("cases", "emit/commit.npk", "fixed int64:NEW_MODE  = 438i64;", "fixed int64:NEW_MODE  = 420i64;"),
    ("cases", "npkar.npk", "if (o.fault != 0i64 && o.fault != EPIPE)", "if (o.fault != 0i64)"),
    ("cases", "npkar.npk", "drop say(@s, FILE_WRITE, raw name_add(@s, \"standard output\"), raw error_words(o.fault));", ""),
    # WP-05
    ("cases", "driver/cli.npk", "if (i >= p.rest.count) { pass raw wrong(s, CLI_NO_ARCHIVE, \"\"); }", "if (i >= p.rest.count) { pass NIL; }"),
    ("cases", "driver/cli.npk", "else if (w.len == 2i64) { p.options = false; }", "else if (w.len == 2i64) { }"),
    ("cases", "driver/cli.npk", "found = is (found == 0i64 - 1i64) : i : 0i64 - 2i64;", "found = i;"),
    ("cases", "driver/cli.npk", "if (s.opts.number == 0i64) { pass raw wrong(s, CLI_BAD_NUMBER, raw name_text(s, p.rest[i])); }", ""),
    ("cases", "driver/cli.npk", "s.opts.no_index = true; s.opts.make_index = false;", "s.opts.no_index = !s.opts.make_index;"),
    ("cases", "driver/words_file.npk", "if (c == 10u8) { continue; }", ""),
    ("cases", "driver/words_file.npk", "(quote == 34u8 && (next == 34u8 || next == 92u8 || next == 10u8))", "quote == 34u8"),
    ("cases", "driver/words_file.npk", "files = files + 1i64;", ""),
    ("cases", "driver/words_file.npk", "while (i > 0i64) decreases i { i = i - 1i64; drop list_push(@todo, inside[i]); }", "for (int64:k in 0i64...inside.count) { drop list_push(@todo, inside[k]); } i = 0i64;"),
    ("cases", "io/json.npk", "if (c == 34u8 || c == 92u8) { drop put_byte(o, 92u8); drop put_byte(o, c); }", "if (c == 92u8) { drop put_byte(o, 92u8); drop put_byte(o, c); }"),
    ("cases", "io/json.npk", "0DC00hexi64 + (c => int64)", "c => int64"),
    ("cases", "driver/messages.npk", "else { for (int64:i in 0i64...s.diags.count) { drop put_message(s, o, s.diags[i]); } }", ""),
    # WP-06; tests/units/run.py has more
    ("cases", "read/number.npk", "good = digit >= 0i64 && digit < base;\n        if (good) { n = (n * base) + digit; }", "if (digit < 0i64 || digit >= base) { break; }\n        n = (n * base) + digit;"),
    ("cases", "read/head.npk", "if (!(raw same_text(raw text_part(text, END_AT, HEADER_END.len), HEADER_END)))", "if (false)"),
    ("cases", "read/head.npk", "if (stored.value > size - h.contents) { pass raw bad(h, ARC_CUT, \"\"); }", ""),
    ("cases", "read/names_gnu.npk", "if (ends && t.ptr[n - 2i64] == 32u8) { n = n - 1i64; }", ""),
    ("cases", "read/names_gnu.npk", "else if (t.ptr[0i64] == 47u8) { x.name = NO_NAME; }", ""),
    ("cases", "read/kind.npk", "if (raw same_text(name, NAME_TABLE)) { pass Role.Table; }", ""),
    ("cases", "read/thin.npk", "a.device == b.device && a.inode == b.inode", "false"),
    ("cases", "read/archive.npk", "while (at < size && !(raw only_newlines(s, src, at, size)))", "while (at < size)"),
    ("cases", "io/calls.npk", "pass raw open_at(path, raw closing(O_RDONLY | O_NONBLOCK), 0i64);", "pass raw open_at(path, raw closing(O_RDONLY), 0i64);"),
    # WP-07
    ("cases", "io/by_name.npk", "else { t.behind[t.groups[g].last] = thing; }", "else { }"),
    ("cases", "edit/select.npk", "p.taken[i] = s.opts.operation != Operation.Move;", ""),
    ("cases", "edit/select.npk", "(s.kind == ArchiveKind.GnuThin && (op ==", "((op =="),
    ("cases", "edit/select.npk", "pass is (s.opts.cut_names) : raw cut_name(s, name, SHORT_NAME_MAX) : name;", "pass name;"),
    ("cases", "edit/select.npk", "is (s.opts.whole_paths) : word : raw short_form(s, word)", "raw short_form(s, word)"),
    ("cases", "edit/select.npk", "else { drop say_member(s, ARC_NO_MEMBER, s.opts.archive, s.opts.words[k], \"\"); }", ""),
    ("cases", "list/table.npk", "(SPECIAL << (2i64 - who))", "(SPECIAL << who)"),
    ("cases", "list/table.npk", "drop put_number(o, len, 6i64);", "drop put_number(o, len, 7i64);"),
    ("cases", "list/table.npk", "if (m.odd_fields) {", "if (false) {"),
    ("cases", "list/table.npk", "if (s.opts.show_places && m.contents >= 0i64)", "if (s.opts.show_places)"),
    ("cases", "list/contents.npk", "if (a.fault == EINVAL || a.fault == ENOSYS) { pass raw put_contents(s, o, c.source, c.at + done, c.len - done); }", ""),
    ("cases", "read/thin.npk", "pass Span{ source: m.source, at: 0i64, len: src.size };", "pass Span{ source: m.source, at: 0i64, len: m.len };"),
    ("cases", "list/clock.npk", "is ((a % b) < 0i64) : (a / b) - 1i64 : a / b", "a / b"),
    ("cases", "list/clock.npk", "- (of_era / 1460i64)", ""),
    # WP-08
    ("zones", "list/clock.npk", "- (year / 100i64));", ");"),
    ("zones", "list/clock.npk", "for (int64:k in 1i64...c.week) { if (days + 7i64 < next) { days += 7i64; } }", "days += 7i64 * (c.week - 1i64);"),
    ("zones", "list/clock.npk", "is (year < 1970i64) : 0i64 - (raw days_to(year, 1i64)) * DAY : 0i64", "0i64"),
    ("zones", "list/clock.npk", "is (from > to) : t < to || t >= from : t >= from && t < to", "t >= from && t < to"),
    ("zones", "list/clock.npk", "raw in_bytes(d, times + seen * size, size) <= t", "raw in_bytes(d, times + seen * size, size) < t"),
    ("zones", "list/clock.npk", "if (later.known) { ahead = later.seconds; }", ""),
    ("zones", "list/clock.npk", "raw in_bytes(d, odd + k * (size + 4i64), size) <= t", "false"),
    ("zones", "list/clock.npk", "=> int64) >= counts[4]) { pass move(none); }", "=> int64) >= 256i64) { pass move(none); }"),
    ("zones", "list/clock.npk", "if (stop > d.len) { pass move(none); }", ""),
    ("cases", "list/clock.npk", "is ((raw byte(tz.value, 0i64)) == 58u8) : 1i64 : 0i64", "0i64"),
    # WP-09
    ("cases", "list/extract.npk", "if (path.len > 0i64 && path.ptr[0i64] == 47u8) { pass true; }", ""),
    ("cases", "list/extract.npk", "if (i - from == 2i64 &&", "if (from == 0i64 && i - from == 2i64 &&"),
    ("cases", "list/extract.npk", "if (t.len == 0i64 || ", "if ("),
    ("cases", "list/extract.npk", "if (raw is_it(s, a.source, text))", "if (false)"),
    ("cases", "list/extract.npk", "discard(raw set_mode(file, m.mode & MODE_BITS));", ""),
    ("cases", "list/extract.npk", "if (s.opts.keep_dates) {", "if (true) {"),
    ("cases", "list/extract.npk", "== TYPE_FILE) { discard(raw remove_file(text)); }", "== TYPE_FILE) { }"),
    ("cases", "list/extract.npk", "if (!(raw extract_member(s, a, o, s.members[wanted[k]], a.source))) { pass NIL; }", "discard(raw extract_member(s, a, o, s.members[wanted[k]], a.source));"),
    ("cases", "emit/copy.npk", "if (a.fault != 0i64) { pass Copied{ read_fault: 0i64, write_fault: a.fault }; }", ""),
    # WP-10
    ("malformed", "list/extract.npk", "if (i - from == 2i64 &&", "if (i - from == 9i64 &&"),
    ("malformed", "read/head.npk", "if (stored.value > size - h.contents) { pass raw bad(h, ARC_CUT, \"\"); }", ""),
    ("malformed", "read/head.npk", "if (front > h.len) { pass raw bad(h, ARC_BAD_HEADER, \"its name is longer than the member\"); }", ""),
    ("malformed", "read/head.npk", "        h.next = at + HEADER_LEN;\n", "        h.next = at;\n"),
    ("malformed", "driver/words_file.npk", "uint8:next = is (i < until) : text[i] : 0u8;", "uint8:next = text[i];"),
    # What a reader found at CP-2
    ("cases", "io/region.npk", "is (cap < most) : cap : most", "cap"),
    ("cases", "io/calls.npk", "| O_TRUNC) | O_NONBLOCK)", "| O_TRUNC))"),
    ("cases", "io/calls.npk", "if (a.fault == 0i64) { discard(raw answer(sys(NR_FCNTL, a.value, F_SETFL, (O_WRONLY => int32) => int64))); }", ""),
    ("cases", "io/paths.npk", "raw part(other, 0i64, raw last_part_at(other))", "raw path_in(raw dir_of(other), \"\")"),
    ("cases", "driver/words_file.npk", "if (c == 92u8 && i == until && quote != 39u8) { continue; }", ""),
    ("cases", "driver/words_file.npk", "fixed int64:MOST_FILES = 2000i64;", "fixed int64:MOST_FILES = 19i64;"),
    ("cases", "driver/words_file.npk", "(c >= 9u8 && c <= 13u8)", "c == 9u8 || c == 10u8"),
    ("cases", "driver/cli.npk", "if (from < until && text.ptr[from] == 43u8) { from = from + 1i64; }", ""),
    ("cases", "driver/cli.npk", "if (w.len == JSON_OPTION.len) { s.opts.json_messages = true; }", "if (false) { }"),
    ("cases", "driver/messages.npk", "if (d.member.i != 0i64) { drop put_key(o, \"member\", false); drop put_json(o, raw name_text(s, d.member)); }", ""),
    ("cases", "driver/messages.npk", "if (d.offset >= 0i64) { drop put_key(o, \"offset\", false);", "if (false) { drop put_key(o, \"offset\", false);"),
    ("cases", "driver/messages.npk", "if (a.fault != 0i64) { drop say(s, FILE_WRITE, s.opts.json_file, raw error_words(a.fault)); }", ""),
    ("cases", "list/extract.npk", "discard(raw cut_file(file, 0i64));", ""),
    ("cases", "list/extract.npk", "drop say_member(s, ARC_NAME_CUT, s.opts.archive, name, \"\");", ""),
    ("cases", "list/contents.npk", "if (c.source.i == 0i64) { continue; }", "if (c.source.i == 0i64) { pass NIL; }"),
    ("cases", "emit/copy.npk", "raw src_load(s, src, at + done, n)", "raw src_load(s, src, at, n)"),
    ("cases", "emit/commit.npk", "string:to = move(place.path);", "string:to = string_concat(raw name_text(s, s.opts.archive), \"\");"),
    ("cases", "read/archive.npk", "is (fault == ENOENT) : FILE_NO_ARCHIVE : FILE_READ", "FILE_NO_ARCHIVE"),
    ("cases", "read/kind.npk", "if (raw same_text(name, NAME_TABLE_OLD)) { pass Role.Table; }", ""),
    ("cases", "read/names_gnu.npk", "if (zero < n) { x.name = raw name_part(s, field, 0i64, zero); }\n    else if (!ends", "if (!ends"),
    ("zones", "list/clock.npk", "is (folder.value.len > 0i64) : move(folder.value) : \"/usr/share/zoneinfo\"", "\"/usr/share/zoneinfo\""),
    # WP-16
    ("symbols", "contracts/formats.npk", "MODULE_IFUNC      = 18i64;", "MODULE_IFUNC      = 15i64;"),
    ("symbols", "objects/coff.npk", "bool:for_ec = s.processor == Processor.Arm64ec;", "bool:for_ec = false;"),
    ("malformed", "objects/bitcode.npk", "if ((raw zero_from(b, at, at + x.len)) != at + x.len) { pass false; }", ""),
    ("malformed", "objects/macho.npk", "if (name >= names_len) { pass false; }", ""),
    # WP-19
    ("cases", "edit/add.npk", "date > p.items[i].entry.date)", "date >= p.items[i].entry.date)"),
    ("cases", "edit/add.npk", "else { p.picker.taken[i] = false; }", ""),
    ("cases", "edit/add.npk", "base = 8i64;", ""),
    ("cases", "edit/plan.npk", "is (s.opts.position == Where.Before) : p.place : p.items[p.place].next", "p.place"),
    ("cases", "edit/plan.npk", "&& raw same_name(s, called, s.opts.place)) { p.place = i; }", "&& false) { }"),
    ("cases", "edit/plan.npk", "if (i == p.place) { drop find_place(s, p); }\n    pass NIL;\n};\n\n// Puts", "pass NIL;\n};\n\n// Puts"),
    ("cases", "edit/change.npk", " || raw is_short(raw name_text(s, e.name))", ""),
    ("cases", "edit/change.npk", "if (s.opts.cut_names) { e.name", "if (false) { e.name"),
    ("cases", "npkar.npk", "if (good && (p.changed || is_new))", "if (good)"),
    ("cases", "objects/gcc.npk", "if (defined) { g.defined[g.known.groups[group].first] = true; }", ""),
    ("cases", "driver/cli.npk", "(s.opts.make_index || s.opts.no_index)", "s.opts.make_index"),
    ("cases", "objects/elf.npk", "gcc_names(f.gcc.count + f.more_of_gcc)", "gcc_names(f.gcc.count)"),
    # WP-20
    ("cases", "edit/remove.npk", "drop put(o, is (i >= 0i64) : \"\\n\" : \"'\\n\");", "drop put(o, \"\\n\");"),
    ("cases", "edit/moving.npk", "pass false;", "continue;"),
    ("cases", "edit/plan.npk", "|| p.picker.names.behind[i] < 0i64) { pass i; }", "|| true) { pass i; }"),
    ("cases", "edit/plan.npk", "if (i == p.place) { drop find_place(s, p); }\n    drop link_at_place", "drop link_at_place"),
    ("cases", "edit/plan.npk", "if (raw same_name(s, p.items[i].called, s.opts.place)) { drop find_place(s, p); }", ""),
    # WP-21
    ("cases", "edit/reindex.npk", "if (a.index == 0i64) { pass raw say(s, ARC_NO_INDEX, s.opts.archive, \"\"); }", ""),
    ("cases", "edit/reindex.npk", "s.entries = raw list_init::<Entry>(16i64);", ""),
    ("cases", "edit/reindex.npk", "if (is_wrong && counts) { pass NIL; }", ""),
    ("cases", "driver/ranlib.npk", "raw last_part_at(path)", "0i64"),
    ("cases", "npkar.npk", "if (s.opts.make_index) { s.opts.operation = Operation.Index; pass raw index_archive(s); }", ""),
    # WP-23
    ("cases", "layout/name_places.npk", "raw same_text(raw text_part(name, 0i64, 9i64), \"__.SYMDEF\")", "false"),
    ("cases", "layout/name_places.npk", "(35u8) { pass !(raw same_text(raw text_part(name, 0i64, 3i64), \"#1/\")) && !(raw same_text(name, \"#1\")); }", "(35u8) { pass true; }"),
    ("diff", "layout/name_places.npk", "pass raw stands_in_header(name.len) && raw is_plain(name);", "pass name.len < 15i64 && raw is_plain(name);"),
    ("diff", "edit/add.npk", "pass is (s.opts.cut_names) : raw cut_name(s, name, SHORT_NAME_MAX) : name;", "pass name;"),
    ("diff", "emit/writer.npk", "if (len > at) { drop put_byte(o, 10u8); }", "if (len > at) { drop put_byte(o, 0u8); }"),
    ("repeat", "edit/add.npk", "    if (s.opts.real_data) {\n        e.date", "    if (true) {\n        e.date"),
    ("repeat", "edit/change.npk", "is (s.opts.real_data) : raw seconds_now() : 0i64", "raw seconds_now()"),
    # WP-22
    ("stopping", "emit/commit.npk", "bool:replace = fault == 0i64 && raw can_replace(d, was, s.sources[there.i - 1i64].file);", "bool:replace = false;"),
    ("stopping", "emit/commit.npk", "    if (d.name.len > 0i64) { discard(raw remove_file(d.name)); }\n    pass fault;", "    pass fault;"),
    ("stopping", "emit/commit.npk", " || (was.fault == 0i64 && !(raw src_is(s, there, was)))", ""),
    ("stopping", "emit/commit.npk", "drop say(s, FILE_COPY_KEPT, s.opts.archive, raw name_text(s, copy));", ""),
    ("stopping", "emit/commit.npk", "discard(raw close_file(d.file));\n    drop say(s, FILE_WRITE,", "discard(raw drop_draft(d));\n    drop say(s, FILE_WRITE,"),
    ("stopping", "edit/change.npk", "if ((raw src_fault(s, c.source)) != 0i64) {", "if (false) {"),
    ("stopping", "edit/add.npk", "if ((raw src_fault(s, id)) != 0i64) {", "if (false) {"),
    ("stopping", "io/source.npk", "if (a.fault != 0i64 && got < len) { pass raw no_bytes(s, id, a.fault); }", "if (a.fault != 0i64 && got < len) { pass Loaded{ at: 0i64, fault: a.fault }; }"),
    ("stopping", "list/extract.npk", "fixed int64:OWN_MODE = 384i64;", "fixed int64:OWN_MODE = 420i64;"),
    ("stopping", "list/extract.npk", "if (fault != 0i64) { drop say(s, is (fault == SRC_CHANGED)", "if (false) { drop say(s, is (fault == SRC_CHANGED)"),
    # WP-24
    ("cases", "layout/thin_names.npk", "if (((raw facts_of_link(t)).mode & TYPE_BITS) == TYPE_LINK) {", "if (false) {"),
    ("cases", "layout/thin_names.npk", "if (!(raw same_text(dir, w.dir))) {", "if (w.dir.len == 0i64) {"),
    ("cases", "layout/name_places.npk", "raw same_name(s, s.entries[i - 1i64].known_as, s.entries[i].known_as)", "false"),
    ("cases", "edit/libraries.npk", "is (thin) : m.inside : m.header,", "m.header,"),
    ("cases", "edit/libraries.npk", "if (c.source.i == 0i64) { pass false; }", "if (c.source.i == 0i64) { pass true; }"),
    ("cases", "edit/add.npk", "if (i > 0i64) { drop plan_add_behind(", "if (false) { drop plan_add_behind("),
    ("cases", "edit/add.npk", "p.items.count - 1i64, e, inner.called[i], thin); }", "p.items.count - 1i64, e, inner.called[i], false); }"),
    ("cases", "edit/kinds.npk", "drop say(s, ARC_THIN, s.opts.archive, is (thin) : \"it's thin, and only T adds files to it\" : \"it isn't thin, so leave out T\");\n    pass false;", "pass true;"),
    ("cases", "edit/add.npk", "e.ends_in_slash = !s.opts.cut_names && (raw", "e.ends_in_slash = (raw"),
    ("cases", "npkar.npk", "if (s.opts.thin && raw is_empty(@p)) { s.kind = was; }", ""),
    ("cases", "edit/plan.npk", "if ((k == i || !p.picker.taken[k]) &&", "if ((k == i) &&"),
    # WP-25, WP-26
    ("cases", "edit/kinds.npk", "if (!thin && s.opts.kind_given) { s.kind = s.opts.kind; }", ""),
    ("cases", "edit/kinds.npk", "if (thin && s.opts.kind_given && s.opts.kind != ArchiveKind.Gnu) {", "if (false) {"),
    ("cases", "edit/kinds.npk", "pass is (macos) : ArchiveKind.Darwin : s.kind;", "pass s.kind;"),
    ("cases", "edit/kinds.npk", "= is (alone) : 0i64 : so_far[g];", "= so_far[g];"),
    ("cases", "edit/change.npk", "if (s.kind == ArchiveKind.Darwin && !s.opts.real_data) { drop number_dates(s); }", ""),
    ("cases", "driver/cli.npk", "if (s.opts.thin && s.opts.kind_given && s.opts.kind != ArchiveKind.Gnu)", "if (false)"),
    ("diff", "layout/traits.npk", "t.names_in_front = true; t.fill = 8i64;", "t.names_in_front = true; t.fill = 4i64;"),
    ("diff", "layout/traits.npk", "t.share_rows = true;", ""),
    ("cases", "edit/add.npk", "raw list_all_weak(s.kind)", "true"),
    ("cases", "edit/libraries.npk", "raw list_all_weak(into)", "true"),
    # WP-27
    ("cases", "edit/libraries.npk", "if (plain) { e.date = 0i64; e.owner = 0i64; e.group = 0i64; e.mode = PLAIN_MODE; }", ""),
    ("cases", "edit/libraries.npk", "e.contents = c.at;", ""),
    ("cases", "edit/add.npk", "if (!thin) { e.name = raw name_to_store(s, w, e.name); }", ""),
    ("cases", "driver/cli.npk", "&& !s.opts.open_archives; // qs and qS are r", "; // qs and qS are r"),
    ("cases", "driver/cli.npk", "if (k == i + 2i64 && s.opts.has_libdeps) { drop add_libdeps(s); }", ""),
    ("cases", "driver/cli.npk", "taken = i + 1i64;", ""),
    ("cases", "emit/writer.npk", "drop put(o, raw name_text(s, s.opts.libdeps));\n        drop put_byte(o, 0u8);", "drop put(o, raw name_text(s, s.opts.libdeps));\n        drop put_byte(o, 10u8);"),
    # WP-28
    ("cases", "driver/script_words.npk", "if (c == 43u8 && raw line_ends(b, i + 1i64, until)) {", "if (false) {"),
    ("cases", "driver/script_words.npk", "t.lines = t.lines + 1i64;\n    t.at = i + 1i64;", "t.at = i + 1i64;"),
    ("cases", "driver/script.npk", "for (int64:i in before...s.diags.count) { s.diags[i].line = d.line; }", ""),
    ("cases", "driver/script.npk", "taken[i] = true;", ""),
    ("cases", "driver/script.npk", "if (!listed || count == 4i64) {", "if (!listed) {"),
    ("cases", "driver/script.npk", "    drop close_desk(s, d);\n    pass good;", "    pass good;"),
    ("cases", "driver/script.npk", "i = raw plan_same(@d.p, i);", "i = NOWHERE;"),
    ("cases", "driver/script.npk", "    drop drop_letters(s);\n", ""),
    ("cases", "driver/script.npk", "    s.opts.verbose = true;\n", ""),
    ("cases", "list/extract.npk", "if (raw is_it(s, from, text)) {", "if (false) {"),
    ("cases", "edit/libraries.npk", " && s.opts.operation != Operation.Script;", ";"),
    ("cases", "driver/script.npk", "while (k != NOWHERE && !(raw same_name(s, d.p.items[k].called, name))) unbounded { k = d.p.items[k].next; }", "k = i;"),
    # The review at CP-4
    ("cases", "io/attributes.npk", "if (size < 0i64 && (raw remove_attribute(to, names, i)).fault != 0i64) { pass false; }", ""),
    ("cases", "io/attributes.npk", "if (!same && (raw set_attribute(", "if (false && (raw set_attribute("),
    ("cases", "io/paths.npk", "at = raw path_beside(at, raw text_of(room[0i64...PATH_ROOM], 0i64, a.value));", "at = raw text_of(room[0i64...PATH_ROOM], 0i64, a.value);"),
    ("cases", "emit/commit.npk", "pass is ((mode & GROUP_RUNS) != 0i64) : kept & (MODE_BITS - SETGID) : kept;", "pass mode & MODE_BITS;"),
    ("cases", "layout/thin_names.npk", "raw real_path(raw dir_of(archive))", "raw real_path(raw dir_of((raw final_path(archive)).path))"),
    ("cases", "driver/cli.npk", "if (p.in_order) { p.options = false; }", ""),
    ("cases", "driver/cli.npk", "if (s.opts.operation == Operation.Move && s.opts.quiet) { s.opts.operation = Operation.Replace; s.opts.from_move = true; }", ""),
    ("cases", "driver/usage.npk", "is (i < OPERATIONS) : \"\" : \"[\"", "\"\""),
    ("stopping", "edit/turns.npk", "        int64:fault = (raw lock_file(a.value)).fault;\n", "        int64:fault = 0i64;\n"),
    ("stopping", "edit/turns.npk", "&& there.inode == locked.inode", ""),
    ("stopping", "edit/turns.npk", "    s.came_late = false;\n    if (tries", "    pass false;\n    if (tries"),
    # WP-29
    ("cases", "driver/cli.npk", "        if (known.len == name.len) { pass i; }\n", ""),
    ("cases", "driver/cli.npk", "if (s.opts.json_list && (s.opts.operation != Operation.List || s.opts.make_index)) {", "if (false) {"),
    ("cases", "list/listing.npk", "row_of[wanted[k]] = k;", "row_of[wanted[k]] = wanted[k];"),
    ("cases", "list/listing.npk", "if (m.source.i != 0i64) { pass raw put_json(o, raw name_text(s, a.called[i])); }", ""),
    ("cases", "read/symbols_listed.npk", "(name != behind && !x.by_name)", "name != behind"),
    ("reports", "read/symbols_listed.npk", "x.wide = h.role == Role.IndexOfMacos || raw", "x.wide = raw"),
    ("cases", "read/names_gnu.npk", "if (t.ptr[i] == 0u8 && of_windows) { break; }\n        if (t.ptr[i] == 10u8 && !of_windows && i", "if (t.ptr[i] == 10u8 && i"),
    ("reports", "check/check.npk", "if (n == from || (field.ptr[from] == 48u8 && n - from > 1i64)) { pass false; }", "if (n == from) { pass false; }"),
    ("reports", "check/check.npk", "if (w.rows[h.row] == 0u8) {", "if (false) {"),
    ("cases", "check/check.npk", "    if (len != h.len) {", "    if (false) {"),
    ("cases", "check/check.npk", "if (w.slashes && (w.table_at != 0i64 || a.index != 0i64)) {", "if (true) {"),
    ("reports", "check/check.npk", "if ((h.contents - (w.first_member - MAGIC_LEN)) % 8i64 != 0i64)", "if (false)"),
    ("reports", "check/check_index.npk", "    if (once) { drop keep_new_ones(s, seen); }\n", ""),
    ("cases", "check/check_index.npk", "&& kind == ObjectKind.Elf && raw has_machine_names(s, x, m, i, c)", "&& false"),
    ("cases", "check/check_index.npk", "|| which[number - 1i64] != member) {", ") {"),
    ("cases", "check/check_index.npk", "if (before.i != 0i64 && !(raw is_before(raw name_text(s, before), text))) {", "if (false) {"),
    ("cases", "check/check_index.npk", "if (!in_order && !x.by_name && s.kind != ArchiveKind.Coff) {", "if (false) {"),
    # WP-30
    ("speed", "io/by_name.npk", "pass h ^ (h >> 32u64);", "pass h & 7u64;"),
    ("speed", "io/source.npk", "AHEAD = 65536i64", "AHEAD = 67108864i64"),
    # WP-31, whose gates find these in real work
    ("links", "objects/elf.npk", "    if (section == SHN_COMMON) { pass true; }\n", "    if (section == SHN_COMMON) { pass false; }\n"),
    ("links", "objects/gcc.npk", "bool:defined = kind != GCC_UNDEFINED && kind != GCC_WEAK_UNDEFINED;", "bool:defined = kind == GCC_UNDEFINED;"),
    ("links", "objects/macho.npk", "if ((type & N_EXT) == 0i64 ||", "if ((type & N_EXT) != 0i64 ||"),
    ("real", "emit/copy.npk", "raw copy_range(from, at + done, file, len - done)", "raw copy_range(from, done, file, len - done)"),
    ("real", "layout/name_places.npk", "pass raw stands_in_header(name.len) &&", "pass"),
    ("real", "io/source.npk", "at - s.window.from <= have - len) {", "at - s.window.from <= have) {"),
    # WP-33: each rung is red if a symbol is missing in an index
    ("rung1", "objects/elf.npk", "    for (int64:k in 0i64...wanted.count) {\n        int64:from", "    for (int64:k in 1i64...wanted.count) {\n        int64:from"),
    ("rung2", "objects/elf.npk", "    for (int64:k in 0i64...wanted.count) {\n        int64:from", "    for (int64:k in 0i64...(wanted.count - 1i64)) {\n        int64:from"),
    # WP-34. Rungs 4 and 6 take too long for this list, and find these too
    ("rung5", "objects/coff.npk", "if (class != COFF_EXTERNAL && class != COFF_WEAK) { pass false; }", "if (class != COFF_WEAK) { pass false; }"),
    ("rung5", "objects/macho.npk", "if ((type & N_EXT) == 0i64 ||", "if ((type & N_EXT) != 0i64 ||"),
    # The review at CP-6
    ("cases", "edit/kinds.npk", "ARC_THIN, s.opts.archive, is (thin) :", "ARC_THIN, s.opts.archive, is (!thin) :"),
    ("stopping", "edit/turns.npk", "    drop say(s, FILE_LOCKED, s.opts.archive, \"\");\n", ""),
    ("cases", "driver/messages.npk", "if (!(raw may_be_written_over(raw name_text(s, s.opts.json_file)))) {", "if (false) {"),
    ("cases", "layout/index.npk", "    has_third = has_third && has_others;\n", ""),
    ("cases", "layout/index.npk", "                x.third[k].entry = i;\n", ""),
    ("cases", "layout/places.npk", "    if (y.index.third_len > 0i64) { at = raw place_after(at, y.index.third_len); }", "   "),
    ("cases", "objects/coff.npk", "pass is (machine == MACHINE_ARM64EC || machine == MACHINE_ARM64X) :", "pass is (machine == MACHINE_ARM64EC) :"),
    ("cases", "read/symbols_listed.npk", " || zero - (names + name) >= left", ""),
    ("cases", "read/names_gnu.npk", "pass Row{ until: is (until > at) : until : 0i64 - 1i64,", "pass Row{ until: 0i64 - 1i64,"),
    ("cases", "check/check.npk", "if (h.form == Form.InFront && h.role != Role.Member) {", "if (false) {"),
    ("cases", "check/check_index.npk", "if (!(raw only_zeros(b, name, over))) {", "if (false) {"),
    ("cases", "check/check_index.npk", " && raw elf_has_own_code(s, c.source, c.at, c.len)", " && false"),
    ("cases", "driver/cli.npk", "s.opts.operation == Operation.Check && raw changes_something(@s.opts)", "false"),
    # What a reader found at CP-7
    ("stopping", "npkar.npk", "drop change_once(s, o, !turn.is_there);", "drop change_once(s, o, (raw facts_of(raw name_text(s, s.opts.archive))).fault == ENOENT);"),
    ("stopping", "edit/reindex.npk", "    if (!turn.is_there) { pass raw say(s, FILE_NO_ARCHIVE, s.opts.archive, \"\"); }\n", ""),
    ("stopping", "driver/script.npk", "        if (!d.turn.is_there) { drop say(s, FILE_NO_ARCHIVE, archive, \"\"); pass false; }\n", ""),
    ("stopping", "driver/script.npk", "    if (d.is_new) { d.turn = raw take_turn(s); }\n", "    if (d.is_new) { d.turn.is_there = (raw facts_of(raw name_text(s, s.opts.archive))).fault != ENOENT; }\n"),
    ("stopping", "emit/commit.npk", "    if (good && unwritten == 0i64) { unwritten = (raw has_arrived(d.file)).fault; }\n", ""),
    ("stopping", "emit/commit.npk", "Answer:a = raw rename_to_new(d.name, to);", "Answer:a = raw rename_file(d.name, to);"),
    ("stopping", "emit/commit.npk", "a = raw second_name(d.name, to);", "a = raw rename_file(d.name, to);"),
    ("cases", "npkar.npk", "s.opts.operation = Operation.Index; ", ""),
    ("cases", "read/kind.npk", "at != MAGIC_LEN && ", "false && "),
    ("cases", "layout/places.npk", "last >= n.value", "last > n.value"),
    ("cases", "layout/places.npk", "    t.always_index = t.always_index || like_index;\n", ""),
    ("cases", "layout/places.npk", "if (like_index && s.opts.no_index) {", "if (false) {"),
    ("cases", "objects/bitcode.npk", "s.processor = Processor.Indifferent;", "s.processor = Processor.Another;"),
    ("cases", "objects/bitcode.npk", " || raw same_text(raw text_part(system, 0i64, 5i64), \"win32\")", ""),
    ("cases", "objects/bitcode.npk", "is (windows) : Processor.Arm64ec : Processor.Another;", "Processor.Arm64ec;"),
    ("cases", "edit/change.npk", "(e.origin != Origin.Old && !files_too)", "e.origin != Origin.Old"),
    ("cases", "edit/change.npk", "bool:all_weak = raw list_all_weak(s.kind);", "bool:all_weak = s.kind == ArchiveKind.Coff;"),
    ("cases", "edit/change.npk", "    drop fit_modes(s);\n", ""),
    ("cases", "edit/change.npk", "if (s.entries[i].origin == Origin.File) { s.entries[i].mode", "if (s.entries[i].origin != Origin.Old) { s.entries[i].mode"),
    ("cases", "driver/script.npk", "    if (raw is_archive(s, path)) { pass true; }\n", ""),
    ("cases", "driver/script.npk", "bool:yes = (raw looks_like(s, id, 0i64, s.sources[id.i - 1i64].size)) != ObjectKind.NoObject;", "bool:yes = false;"),
    ("cases", "edit/kinds.npk", "(s.opts.operation == Operation.Replace && !s.opts.from_move)", "s.opts.operation == Operation.Replace"),
    ("cases", "edit/add.npk", "(s.opts.thin || s.opts.open_archives) && raw is_archive", "(thin || s.opts.open_archives) && raw is_archive"),
    ("cases", "edit/add.npk", "if (opens && i < 0i64) {", "if (opens) {"),
    # What two readers found after that, one in what npkar reads, and one in what it writes
    ("cases", "objects/elf.npk", "if (f.plain.type != 0i64 && raw is_inside(@e, f.plain))", "if (false)"),
    ("cases", "objects/elf.npk", " && (raw sources_of(s, @e, f.table)) <= 1i64", ""),
    ("cases", "objects/bitcode.npk", "            n = raw nothing_noted();\n", ""),
    ("cases", "objects/assembly.npk", "raw dialect(59u8, 37u8)", "raw dialect(0u8, 59u8)"),
    ("cases", "objects/assembly.npk", "|| raw begins_with(arch, \"thumb\")) { pass raw dialect(64u8,", "|| raw begins_with(arch, \"thumb\")) { pass raw dialect(35u8,"),
    ("symbols", "objects/assembly.npk", " || (c == 35u8 && is_new)", ""),
    ("symbols", "objects/assembly.npk", "is_comment = !has_version;", ""),
    ("symbols", "objects/assembly.npk", "if (close < until && b[close] == 39u8) {", "if (false) {"),
    ("symbols", "objects/assembly.npk", "k > i + 2i64", "true"),
    ("symbols", "objects/assembly.npk", "((word.ptr[i] | 32u8) != (name.ptr[i] | 32u8))", "(word.ptr[i] != name.ptr[i])"),
    ("cases", "objects/assembly.npk", "if (raw is_directive(word, \".end\")) {", "if (false) {"),
    ("cases", "objects/assembly.npk", "if (!k.offered[f]) { drop list_push(@s.symbols, full); }", "drop list_push(@s.symbols, full);"),
    ("cases", "objects/assembly.npk", "if (raw same_text(raw text_part(t, i, 3i64), \"@@@\"))", "if (false)"),
    ("cases", "objects/coff.npk", "if (names_len == 0i64) { names_len = 4i64; }", ""),
    ("cases", "objects/coff.npk", "if (gcc_counts && lists.at.count > 0i64) {", "if (false) {"),
    ("cases", "objects/coff.npk", "bool:has_plain = good && ", "bool:has_plain = false && "),
    ("cases", "objects/coff.npk", "(more == 240i64 &&", "(false &&"),
    ("cases", "objects/coff.npk", "at > len - (4i64 + COFF_HEADER)) { pass 0i64 - 1i64; } // MZ", "true) { pass 0i64 - 1i64; } // MZ"),
    ("cases", "read/kind.npk", "{ g.kind = ArchiveKind.Coff; g.sure = true; }", "{ drop settle(g, ArchiveKind.Coff); }"),
    ("cases", "read/kind.npk", "raw same_text(raw text_part(name, name.len - 2i64, 2i64), \">/\")", "raw same_text(name, NAME_EC_SYMBOLS)"),
    ("cases", "read/archive.npk", "{ g.aligned = false; }", "{ }"),
    ("cases", "read/names_gnu.npk", "else if (!ends && cut > 1i64 && cut < n && t.ptr[cut - 1i64] == 47u8) {", "else if (false) {"),
    ("cases", "read/names_gnu.npk", "(t.len - at > NAME_MAX + 2i64)", "(false)"),
    ("cases", "edit/change.npk", "    if (a.unmade.i != 0i64) { drop say_member(s, ARC_UNMADE, s.opts.archive, a.unmade, \"\"); }\n", ""),
    ("cases", "edit/change.npk", " || (s.kind != ArchiveKind.Gnu && !s.opts.cut_names)", ""),
    ("cases", "edit/reindex.npk", "        if (s.members.count == 0i64) { s.kind = raw kind_for_new(s); }\n", ""),
    ("cases", "layout/places.npk", "> NAME_WIDTH - 2i64) {", "> NAME_WIDTH) {"),
    ("cases", "check/check_index.npk", "        if (unsure) { wrong = \"\"; }\n", ""),
    ("cases", "driver/script.npk", "if (s.members.count == 0i64 && !s.opts.thin) { s.kind = raw kind_for_new(s); }", ""),
    ("cases", "driver/script.npk", "if ((d.is_new || s.members.count == 0i64) &&", "if (d.is_new &&"),
    ("cases", "driver/script.npk", ".mode & TYPE_BITS) != TYPE_FILE) {", ".mode & TYPE_BITS) == 0i64) {"),
    ("cases", "driver/cli.npk", "if (!s.opts.as_ranlib) { drop find_operation(s, @p); }", ""),
    ("cases", "driver/cli.npk", "if (s.opts.has_libdeps) { drop wrong(s, CLI_DOESNT_FIT, \"l is given twice\"); }", ""),
    ("cases", "driver/cli.npk", " || (s.opts.operation == Operation.List && s.opts.make_index)) { // N,", ") { // N,"),
    ("cases", "edit/add.npk", "{ base = 2i64; i = i + 2i64; }", "{ }"),
    ("cases", "edit/add.npk", "pass is (is_last && ", "pass is (false && "),
    ("stopping", "edit/turns.npk", "{ since = raw seconds_running(); }", "{ }"),
    ("stopping", "edit/turns.npk", "    s.exit_code = code;\n", ""),
    ("stopping", "emit/commit.npk", " || a.fault == ENOSYS || a.fault == EINVAL) {", ") {"),
    ("cases", "objects/bitcode.npk", "bool:shows = r.numbers[3i64] == CALL_VECTOR || ", "bool:shows = "),
    ("symbols", "objects/bitcode.npk", "x.call != 0i64 && !(m.for_windows && b[at] == 63u8)", "x.call != 0i64"),
    ("symbols", "objects/bitcode.npk", " && (r.numbers[3i64] == CALL_STD || r.numbers[3i64] == CALL_FAST)", " && r.numbers[3i64] == CALL_STD"),
    ("symbols", "objects/arguments.npk", "if (by_value == 0i64 - 1i64) { continue; }", ""),
    ("symbols", "objects/arguments.npk", "is (by_value >= 0i64) : by_value : t.params[at + 2i64 + k]", "t.params[at + 2i64 + k]"),
    ("symbols", "objects/arguments.npk", "if (!packed) { at = raw up_to(at, x.align);", "if (true) { at = raw up_to(at, x.align);"),
    ("symbols", "objects/arguments.npk", "is (wide || for_windows) : raw size_of(16i64, 16i64) : raw size_of(12i64, 4i64)", "raw size_of(16i64, 16i64)"),
    ("cases", "objects/arguments.npk", "if (align == 8i64 && !wide && !for_windows) { align = 4i64; }", ""),
    ("symbols", "objects/arguments.npk", "(t.params[at + 1i64] != 0i64 && counted > 0i64) : 0i64 - 1i64 : sum", "(false) : 0i64 - 1i64 : sum"),
    # What a reader found in the code of that day
    ("cases", "driver/cli.npk", "        p.options = true;\n        drop read_words(s, p);\n", "        drop read_words(s, p);\n"),
    ("cases", "driver/cli.npk", "if (p.words.count == 0i64) { drop wrong(s, CLI_NO_ARCHIVE, \"\"); }", "drop wrong(s, CLI_NO_ARCHIVE, \"\");"),
    ("cases", "objects/assembly.npk", "k.at_end = (raw skip_blanks(t, at, until)) >= until;", "k.at_end = true;"),
    ("symbols", "objects/assembly.npk", " || (d.braces && (c == 123u8 || c == 125u8))", ""),
    ("symbols", "objects/assembly.npk", " && !(c == 36u8 && in_name)", ""),
    ("symbols", "objects/assembly.npk", "bool:in_name = in_word && !(b[word] >= 48u8 && b[word] <= 57u8);", "bool:in_name = in_word;"),
    ("cases", "objects/bitcode.npk", "raw dialect_of(triple, m.for_apple || by_maker)", "raw dialect_of(triple, raw same_text(raw part_of_triple(triple, 1i64), \"apple\"))"),
    ("cases", "objects/elf.npk", "if (f.llvm.type != 0i64 || (f.plain.type", "if ((f.llvm.type != 0i64 && f.plain.type == 0i64) || (f.plain.type"),
    ("cases", "objects/elf.npk", " || (raw group_of(s, @there, t)) >= 0i64) { continue; }", ") { continue; }"),
    ("cases", "edit/change.npk", "    if (!(raw cut_unreadable_names(s))) { pass false; }\n", ""),
    ("cases", "edit/change.npk", "if (!thin && raw is_short(t)) { continue; }", ""),
    ("cases", "edit/change.npk", "if (thin) { drop say(s, FILE_NO_MEMBER,", "if (false) { drop say(s, FILE_NO_MEMBER,"),
    ("cases", "objects/elf.npk", " || (f.plain.type == 0i64 && (raw sources_of(s, @e, f.table)) > f.gcc.count)", ""),
    ("cases", "objects/elf.npk", "(raw sources_of(s, @e, f.table)) > f.gcc.count", "true"),
    ("cases", "driver/cli.npk", "        p.by_number = false;\n        s.opts.only_newer = false;\n", ""),
]


def files():
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "src", "tests", "scripts", "roadmap/plan"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [name for name in out.splitlines() if (ROOT / name).exists()]


def plant(number, names):
    """Nothing if the fault is found, or what went wrong."""
    gate, path, there, instead = FAULTS[number]
    with tempfile.TemporaryDirectory(prefix="npkar-planted-") as folder:
        copy = pathlib.Path(folder)
        for name in names:
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, copy / name)
        os.symlink(ROOT / ".nitpick", copy / ".nitpick")
        source = copy / "src" / path
        text = source.read_text()
        if text.count(there) != 1:
            return f"{path} has this {text.count(there)} times: {there!r}"
        source.write_text(text.replace(there, instead))
        # At -O0 it's built four times as fast, but it isn't what anybody would measure
        name = "npkar" if gate == "speed" else "npkar-O0"
        r = subprocess.run(["scripts/build.sh", "-O2" if gate == "speed" else "-O0", "src/npkar.npk", f"build/{name}"], cwd=copy, capture_output=True, text=True)
        if r.returncode:
            return f"it can't be built: {(r.stdout + r.stderr)[:300]}"
        if gate != "speed":
            os.symlink(name, copy / "build/npkar")
        r = subprocess.run(GATES[gate], cwd=copy, capture_output=True, text=True, env={**os.environ, "NPKAR": str(copy / f"build/{name}"), "TROPHY_SOURCES": str(ROOT / "build/tools/sources")})
        if r.returncode == 0:
            return f"`{gate}` doesn't find it"
        if r.returncode != 1 or "Traceback" in r.stderr:
            return f"`{gate}` ends with {r.returncode}: {r.stderr[-300:]}"
        return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--some", action="store_true")
    parser.add_argument("-j", type=int, default=max(2, (os.cpu_count() or 2) // 2))
    parser.add_argument("words", nargs="*")
    a = parser.parse_args()
    chosen = [i for i, fault in enumerate(FAULTS) if not a.words or str(i) in a.words or any(not w.isdecimal() and w in fault[1] for w in a.words)]
    if a.some:
        chosen = chosen[::max(1, len(chosen) // SOME)]
    if not chosen:
        parser.error("no fault is chosen by that")
    names, missed = files(), 0
    for i, (_, path, there, _) in enumerate(FAULTS):  # the chosen ones find this out too, but only after a while
        times = (ROOT / "src" / path).read_text().count(there)
        if times != 1 and i not in chosen:
            missed += 1
            print(f"{i}, {path} has this {times} times: {there!r}")
    with concurrent.futures.ThreadPoolExecutor(a.j) as pool:
        for i, wrong in zip(chosen, pool.map(lambda i: plant(i, names), chosen)):
            if wrong:
                missed += 1
                print(f"{i}, {FAULTS[i][1]}, {FAULTS[i][2][:70]!r}: {wrong}")
    print(f"{max(0, len(chosen) - missed)} of {len(chosen)} planted faults are found" + (f" ({len(FAULTS)} in all)" if len(chosen) < len(FAULTS) else ""))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
