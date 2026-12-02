#!/usr/bin/env python3
"""tests/java-reader/ident/gen.py [--check | --list]: runs Ident.java on the JDK on the PATH and writes
src/java/ident.rs, the ranges of the code points a Java source's identifier may start with and go on with, which the
Java scanner reads (src/java/scanner.rs). scalac's own Java scanner asks the JVM it runs on (Character's
isUnicodeIdentifierStart and isUnicodeIdentifierPart, JavaScanners.scala 345 and 405 at 3.8.4), so each JDK's Unicode
decides for scalac. With --check it writes nothing. Under the table's own JDK (the one ident.rs names) every one of the
1,114,112 code points must agree. Under another JDK the code points apart must equal apart-<feature version>.txt beside
this file, which --list writes on that JDK. A difference with no list, a stale list, or a list for a JDK with none
apart fails."""
import os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'support'))
import jvm  # noqa: E402
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
OUT = os.path.join(ROOT, 'src', 'java', 'ident.rs')
with tempfile.TemporaryDirectory() as d:
    subprocess.run(jvm.javac('-d', d, os.path.join(HERE, 'Ident.java')), check=True)
    lines = subprocess.run(jvm.java('-cp', d, 'Ident'), check=True, capture_output=True, text=True).stdout.splitlines()
version = lines[0].lstrip('# ').strip()
ranges = {'start': [], 'part': []}
for l in lines[1:]:
    kind, lo, hi = l.split()
    ranges[kind].append((int(lo), int(hi)))
def table(name, rs):
    body = ''.join(f'    ({lo:#x}, {hi:#x}),\n' for lo, hi in rs)
    return f'pub const {name}: &[(u32, u32)] = &[\n{body}];\n'
text = (f'//! The code points a Java source\'s identifier may start with (`START`) and go on with (`PART`), as scalac 3.8.4\'s\n'
        f'//! Java scanner reads them, in ranges: written by tests/java-reader/ident/gen.py from {version}\n'
        f'//! (Ident.java beside it), which the suite checks again. Do not edit by hand.\n\n'
        + table('START', ranges['start']) + '\n' + table('PART', ranges['part']) + '\n'
        + '/// Whether `c` may start an identifier.\npub fn is_start(c: char) -> bool {\n    within(START, c as u32)\n}\n\n'
        + '/// Whether `c` may go on an identifier.\npub fn is_part(c: char) -> bool {\n    within(PART, c as u32)\n}\n\n'
        + 'fn within(ranges: &[(u32, u32)], c: u32) -> bool {\n    ranges.binary_search_by(|&(lo, hi)| if hi < c { std::cmp::Ordering::Less } else if lo > c { std::cmp::Ordering::Greater } else { std::cmp::Ordering::Equal }).is_ok()\n}\n')
def read_list(text):
    """A committed list read exactly: every line a record, the file ending in a newline, no blank line, no duplicate,
    in sorted order. Returns (records, why it is malformed or '')."""
    if text == '':
        return [], ''
    if not text.endswith('\n'):
        return None, 'the list does not end in a newline'
    lines = text[:-1].split('\n')
    if '' in lines:
        return None, 'the list has a blank line'
    if len(set(lines)) != len(lines):
        return None, 'the list has a duplicate'
    if lines != sorted(lines):
        return None, 'the list is unsorted'
    return lines, ''


assert read_list('start\tU+0041\n') == (['start\tU+0041'], '')
assert read_list('start\tU+0041\nstart\tU+0041') == (None, 'the list does not end in a newline')   # the review's
assert read_list('start\tU+0041\n\n') == (None, 'the list has a blank line')
assert read_list('start\tU+0041\nstart\tU+0041\n') == (None, 'the list has a duplicate')
assert read_list('start\tU+0042\nstart\tU+0041\n') == (None, 'the list is unsorted')


def judge(apart, listed, own):
    """The check by JDK: under the table's own JDK nothing apart and no list; under another, the code points apart
    exactly as that JDK's committed list, generated on it (`--list`); a difference with no list, a stale list, or a
    list for a JDK with none apart fails."""
    if own:
        return 'a list for the table\'s own JDK' if listed is not None else ('apart under the table\'s own JDK' if apart else '')
    if listed is None:
        return 'apart with no list for this JDK' if apart else ''
    return '' if listed == apart and apart else ('a list for a JDK with none apart' if not apart else 'the list is stale')


assert judge([], None, True) == '' and judge(['start\tU+0041'], None, True) and judge([], [], True)
assert judge([], None, False) == '' and judge(['start\tU+0041'], ['start\tU+0041'], False) == ''
assert judge(['start\tU+0041'], None, False) == 'apart with no list for this JDK'
assert judge(['start\tU+0041', 'start\tU+0042'], ['start\tU+0041'], False) == 'the list is stale'   # one added
assert judge(['start\tU+0041'], ['start\tU+0041', 'part\tU+0042'], False) == 'the list is stale'   # one taken out
assert judge([], ['start\tU+0041'], False) == 'a list for a JDK with none apart'
if '--check' in sys.argv or '--list' in sys.argv:
    def points(src):
        import re
        out = {}
        for name in ('START', 'PART'):
            block = src.split(f'pub const {name}')[1].split('];')[0]
            s = set()
            for lo, hi in re.findall(r'\((0x[0-9a-f]+), (0x[0-9a-f]+)\)', block):
                s.update(range(int(lo, 16), int(hi, 16) + 1))
            out[name] = s
        return out
    have, want = points(open(OUT).read()), points(text)
    apart = sorted(f'{n.lower()}\tU+{c:04X}' for n in ('START', 'PART') for c in have[n] ^ want[n])
    own = re.search(r'from java (\d+)', open(OUT).read()).group(1)
    feature = re.match(r'java (\d+)', version).group(1)
    listed_path = os.path.join(HERE, f'apart-{feature}.txt')
    if '--list' in sys.argv:
        if feature == own:
            sys.exit(f'--list: java {feature} is the table\'s own JDK, which has no list')
        open(listed_path, 'w').write(''.join(a + '\n' for a in apart))
        sys.exit(print(f'wrote {listed_path}: {len(apart)} code points apart from {version}'))
    listed, malformed = read_list(open(listed_path).read()) if os.path.exists(listed_path) else (None, '')
    bad = malformed or judge(apart, listed, feature == own)
    print(f'java-sources ident: {len(apart)} code points apart from {version} over all 1114112 (start and part)'
          + (f', as apart-{feature}.txt lists' if listed is not None and not bad else '') + (f'; {bad}' if bad else ''))
    sys.exit(1 if bad else 0)
open(OUT, 'w').write(text)
print(f'wrote {OUT}: {len(ranges["start"])} start ranges, {len(ranges["part"])} part ranges, {version}')
