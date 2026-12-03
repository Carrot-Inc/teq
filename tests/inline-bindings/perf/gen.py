#!/usr/bin/env python3
"""tests/inline-bindings/perf/gen.py: the programs whose compile cost is measured on the inline methods of an object
called through a receiver, five shapes at three sizes each, every program a function of its shape and size alone (the
same bytes on every run, on every machine):

  gen.py --list           the programs, a line each: name, shape, size, what one site holds
  gen.py generate <dir>   writes <dir>/src/<program>/*.scala and <dir>/manifest.json (a directory under out/, new or
                          one this script wrote before: it holds the mark file MARK; src/ is written again whole,
                          anything else beside it is left as it is), then holds what it wrote to the checks below
  gen.py --self-test      generates three times (here, and in two processes of other hash seeds), holds the trees to
                          each other byte for byte and to the checks, then plants bad trees, each to be caught by its
                          check; exit 2 when wrong

A program is `package <program>`, files of its own:
  Lib.scala               Trace (the checksum), the object O whose inline methods the sites call, receiver(); it
                          compiles alone, so the sites build against its source or against its jar
  Sites0 .. Sites7.scala  an object each, one def of 8 sites: 64 sites, in eight units for the workers
  Main.scala              `@main def perf`: runs the sites in order, then prints one line,
                          `<program> checksum <c> receivers <r>`
A site is `Trace.mix(<i> + receiver().<call>)`. The checksum folds every site's value in order, and O's initializer
(`Trace.mix(7)`, where O has one) where it runs; `receivers` counts the evaluations of receiver(), a def call that
returns O. That prefix is impure, so no expansion takes it for a path; its this-proxy's right side is the static module
itself (Inliner.scala 365, `ref(rhsClsSym.sourceModule)`), so scalac never evaluates it (as in the receiver table's e
cells) and prints `receivers 0`. No site instantiates a kept class or reads a value of the opaque type.

O declares `opaque type T = Int` in every shape. Without it a static object's `this` is elided (canElideThis,
Inliner.scala 507-511) and no proxy is made; with it an expansion binds the opaque proxy of its prefix, `$proxyN`
(addOpaqueProxies, 409), and the this-proxy `O$_this` (computeThisBindings, 340), as scalac's -Xprint:inlining of
L0's design program Mechanisms.scala shows for one level. What a nested level binds is read from that code, not from a
print: no print of scalac's in this directory has an inline method calling another through its object's `this`.

  depth_N     N = 8, 16, 32. `d0 = this.n`, `d<j> = this.d<j-1> + this.n`, the site calls d<N-1>: N expansions
              nested N deep, the prefix of each nested call the enclosing expansion's this-proxy, so each level binds
              its opaque proxy and this-proxy and keeps one read of them: one retained node a level, whose drop
              counts the whole subtree below it. 32 is scalac's -Xmax-inlines, the deepest nesting it expands
              (Inlines.scala 183, `enclosingInlineds.length < XmaxInlines`: the 32nd call has 31 around it)
  dup_N       N = 8, 16, 32. `inline def rep(inline x: Int): Int = x + x + ...`, N copies, `leaf = this.n`,
              `dup = rep(this.leaf)`: the argument, an inline call through O's `this`, stands N times in the
              expansion, Mechanisms' nestedTwice at N. dotty expands the argument as it types rep's call (InlineTyper
              typedSelect, inlineIfNeeded, 888-908) and copies the expansion at each use of x (tryInlineArg, 834;
              typedIdent, 877). MATCHED to depth_N: a site holds N reads of O's n, each through a proxy pair of its
              own, and N - 1 additions in both; dup_N has one proxy pair more (dup's own) and nests 3 deep where
              depth_N nests N deep, so the two differ in the nesting the drop counts over, not in final size
  unused_N    N = 8, 16, 32. `final class Link(val prev: Link)`; `u0(l: Link) = 1`,
              `u<j>(l: Link) = this.u<j-1>(new Link(l))`, the site calls `u<N-1>(new Link(null))`: N expansions
              nested N deep, each binding its parameter to `new Link(<the enclosing one's binding>)` and the proxies
              of its prefix, none read. `new Link(..)` is elideable (a NoInits class's constructor is stable,
              SymDenotations.scala 97-99; isPureApply), and not a path (a path binds nothing, Inliner.scala 325), so
              each binding is made and goes when the level below has dropped its own: a chain, dropped from the
              innermost out, the proxies in a second round (dropUnusedDefs, 1102, again at 1193). O here is
              deliberately NoInits (no initializer, no val), so its top opaque proxy, a cast of O, goes too
  typeonly_K  K = 1, 8, 64. `typesOnly` is K vals `val x<j>: Option[T] = None`, then 1: O's `this` referenced in
              types alone (Mechanisms' typesOnly at K), each a type tree whose path counts (`updateTermRefCounts`)
  kept_K      K = 1, 4, 16. `kept` is K local classes `class C<j>` (`def get: Int = O.this.n`,
              `def me: C<j> = this`), none instantiated, then 1: each class kept, its body reading O's this-proxy
              (Mechanisms' kept at K). 16 is the top since each copy is a class of its own: 1,024 at 64 sites
"""
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

MARK = '.inline-bindings-perf'
FILES, PER_FILE = 8, 8
SITES = FILES * PER_FILE
MAX_INLINES = 32
SIZES = [('depth', (8, 16, 32)), ('dup', (8, 16, 32)), ('unused', (8, 16, 32)),
         ('typeonly', (1, 8, 64)), ('kept', (1, 4, 16))]
FILE_NAMES = ['Lib.scala'] + ['Sites%d.scala' % f for f in range(FILES)] + ['Main.scala']
# What a tracked file may not hold (tests/tree-paths.sh's kinds): a home directory with its login, a session's
# temporary directory. Written in pieces, so that this file is no hit of the pattern.
MACHINE_PATH = re.compile(r'/ho' r'me/[A-Za-z_][A-Za-z0-9._-]*/|/Us' r'ers/[A-Za-z_][A-Za-z0-9._-]*/'
                          r'|/tmp/tmp\.[A-Za-z0-9]{6,}|/var/folders/[A-Za-z0-9_]{2}/|/tmp/cla' r'ude-[0-9]')

SHAPE_DOC = {
    'depth': 'N nested inline calls through the object receiver, each level reading O.this.n through its proxies',
    'dup': 'an inline call through O.this as an inline argument copied N times, matched to depth_N',
    'unused': 'N nested inline calls, each binding new Link(<the enclosing binding>), none read: a chain dropped',
    'typeonly': 'K local vals typed Option[T]: O.this referenced in types alone',
    'kept': 'K local classes reading O.this, kept and never instantiated',
}

# ---------------------------------------------------------------- the programs

TRACE = '''object Trace:
  var value: Int = 17
  var receivers: Int = 0
  def mix(v: Int): Unit =
    value = (value * 31 + v) % 1000003
'''

RECEIVER = '''def receiver(): O.type =
  Trace.receivers += 1
  O
'''


def obj(init):
    """O's head: its initializer (where it has one), the opaque type that makes the proxies, the val the reads read."""
    head = 'object O:\n'
    if init:
        head += '  Trace.mix(7)\n'
    head += '  opaque type T = Int\n'
    if init:
        head += '  val n: Int = 3\n'
    return head


def depth(n):
    body = '  inline def d0: Int = this.n\n'
    body += ''.join('  inline def d%d: Int = this.d%d + this.n\n' % (j, j - 1) for j in range(1, n))
    return obj(True) + body, 'd%d' % (n - 1), {'nesting': n, 'reads': n, 'proxy_pairs': n}, \
        '%d nested inline calls, %d reads of O.this.n' % (n, n)


def dup(n):
    body = '  inline def leaf: Int = this.n\n  inline def dup: Int = rep(this.leaf)\n'
    rep = '\ninline def rep(inline x: Int): Int = %s\n' % ' + '.join(['x'] * n)
    return obj(True) + body + rep, 'dup', {'nesting': 3, 'reads': n, 'proxy_pairs': n + 1, 'copies': n}, \
        'an argument copied %d times, %d reads of O.this.n' % (n, n)


def unused(n):
    body = '  inline def u0(l: Link): Int = 1\n'
    body += ''.join('  inline def u%d(l: Link): Int = this.u%d(new Link(l))\n' % (j, j - 1) for j in range(1, n))
    return 'final class Link(val prev: Link)\n\n' + obj(False) + body, 'u%d(new Link(null))' % (n - 1), \
        {'nesting': n, 'reads': 0, 'bindings': n}, '%d nested inline calls, %d bindings of new Link, none read' % (n, n)


def typeonly(k):
    body = '  inline def typesOnly: Int =\n'
    body += ''.join('    val x%d: Option[T] = None\n' % j for j in range(k)) + '    1\n'
    return obj(True) + body, 'typesOnly', {'nesting': 1, 'type_refs': k}, \
        '%d vals typed Option[T], O.this in types alone' % k


def kept(k):
    body = '  inline def kept: Int =\n'
    for j in range(k):
        body += '    class C%d:\n      def get: Int = O.this.n\n      def me: C%d = this\n' % (j, j)
    body += '    1\n'
    return obj(True) + body, 'kept', {'nesting': 1, 'classes': k}, \
        '%d local classes reading O.this, none instantiated' % k


MAKERS = {'depth': depth, 'dup': dup, 'unused': unused, 'typeonly': typeonly, 'kept': kept}


def programs():
    """[(name, shape, size, {file: text}, site, phrase)] in a fixed order: the shapes as SIZES lists them, each
    smallest first."""
    out = []
    for shape, sizes in SIZES:
        for size in sizes:
            name = '%s_%d' % (shape, size)
            o, call, site, phrase = MAKERS[shape](size)
            pkg = 'package %s\n\n' % name
            files = {'Lib.scala': pkg + TRACE + '\n' + o + '\n' + RECEIVER}
            for f in range(FILES):
                s = pkg + 'object Sites%d:\n  def run(): Unit =\n' % f
                s += ''.join('    Trace.mix(%d + receiver().%s)\n' % (f * PER_FILE + i, call) for i in range(PER_FILE))
                files['Sites%d.scala' % f] = s
            main = pkg + '@main def perf(): Unit =\n' + ''.join('  Sites%d.run()\n' % f for f in range(FILES))
            main += '  println("%s checksum " + Trace.value + " receivers " + Trace.receivers)\n' % name
            files['Main.scala'] = main
            out.append((name, shape, size, files, dict(site, call='receiver().' + call, sites=SITES), phrase))
    return out


def manifest(progs):
    return {
        'programs': [{'name': name, 'shape': shape, 'size': size, 'main': name + '.perf', 'files': list(files),
                      'site': site, 'doc': phrase} for name, shape, size, files, site, phrase in progs],
        'shapes': SHAPE_DOC,
        'sites': SITES,
        'output': '<program> checksum <c> receivers <r>',
    }


def write(out):
    """Writes every program into out/src and the manifest beside it; out is new or holds MARK."""
    out = pathlib.Path(out)
    if out.exists() and any(out.iterdir()) and not (out / MARK).is_file():
        sys.exit('gen.py: %s is neither new nor written by gen.py (no %s): not written' % (out, MARK))
    out.mkdir(parents=True, exist_ok=True)
    (out / MARK).write_text('the programs of tests/inline-bindings/perf/gen.py\n', encoding='utf-8')
    src = out / 'src'
    if src.exists():
        shutil.rmtree(src)
    src.mkdir()
    progs = programs()
    for name, _, _, files, _, _ in progs:
        (src / name).mkdir()
        for f, text in files.items():
            (src / name / f).write_bytes(text.encode('utf-8'))
    (out / 'manifest.json').write_bytes((json.dumps(manifest(progs), indent=1) + '\n').encode('utf-8'))
    return progs


# ---------------------------------------------------------------- the checks of a written tree


def measure(shape, lib):
    """What the Lib.scala of a program of the shape holds, read from its text: the size its name says, and the reads of
    O's n a site keeps (depth and dup), or None where the text is not of the shape."""
    if shape == 'depth':
        defs = re.findall(r'^  inline def d(\d+): Int = (.*)$', lib, re.M)
        chain = all(int(j) == i and body == ('this.n' if i == 0 else 'this.d%d + this.n' % (i - 1))
                    for i, (j, body) in enumerate(defs))
        return (len(defs), len(defs)) if defs and chain else None
    if shape == 'dup':
        rep = re.findall(r'^inline def rep\(inline x: Int\): Int = (.*)$', lib, re.M)
        leaf = re.findall(r'^  inline def leaf: Int = (.*)$', lib, re.M)
        if len(rep) != 1 or len(leaf) != 1 or '  inline def dup: Int = rep(this.leaf)\n' not in lib:
            return None
        copies = len(re.findall(r'\bx\b', rep[0]))
        return copies, copies * leaf[0].count('this.n')
    if shape == 'unused':
        defs = re.findall(r'^  inline def u(\d+)\(l: Link\): Int = (.*)$', lib, re.M)
        chain = all(int(j) == i and body == ('1' if i == 0 else 'this.u%d(new Link(l))' % (i - 1))
                    for i, (j, body) in enumerate(defs))
        return (len(defs), 0) if defs and chain and re.search(r'^  val ', lib, re.M) is None else None
    if shape == 'typeonly':
        return len(re.findall(r'^    val x\d+: Option\[T\] = None$', lib, re.M)), 0
    if shape == 'kept':
        return len(re.findall(r'^    class C\d+:$', lib, re.M)), 0
    return None


def check(out, listed):
    """The problems of the tree written into out, each `<kind>: <what>`, against the programs listed (name, shape,
    size): coverage, files, packages, sites, sizes as named and growing, depth and dup matched, nesting within
    scalac's limit, no two programs alike, no machine's path, the manifest."""
    out = pathlib.Path(out)
    problems = []
    src = out / 'src'
    have = sorted(p.name for p in src.iterdir()) if src.is_dir() else []
    names = [name for name, _, _ in listed]
    problems += ['missing: %s' % n for n in names if n not in have]
    problems += ['stray: %s' % n for n in have if n not in names]
    texts, measured, digests = {}, {}, {}
    for name, shape, size in listed:
        d = src / name
        if not d.is_dir():
            continue
        present = sorted(p.name for p in d.iterdir())
        if present != sorted(FILE_NAMES):
            problems.append('files: %s holds %s' % (name, ', '.join(present)))
        files = {}
        for f in FILE_NAMES:
            p = d / f
            if not p.is_file():
                continue
            text = p.read_bytes().decode('utf-8', 'replace')
            files[f] = text
            if not text:
                problems.append('empty: %s/%s' % (name, f))
                continue
            if not text.startswith('package %s\n' % name):
                problems.append('package: %s/%s is not of package %s' % (name, f, name))
            if MACHINE_PATH.search(text):
                problems.append("path: %s/%s names a machine's path" % (name, f))
        texts[name] = files
        sites = sum(len(re.findall(r'^    Trace\.mix\(\d+ \+ receiver\(\)\.', files.get('Sites%d.scala' % f, ''), re.M))
                    for f in range(FILES))
        if sites != SITES:
            problems.append('sites: %s has %d sites, not %d' % (name, sites, SITES))
        if '@main def perf(): Unit =\n' not in files.get('Main.scala', '') or \
                '  println("%s checksum " + Trace.value' % name not in files.get('Main.scala', ''):
            problems.append('main: %s/Main.scala prints no checksum line of its name' % name)
        m = measure(shape, files.get('Lib.scala', ''))
        if m is None or m[0] != size:
            problems.append('size: %s holds %s, not %d' % (name, 'nothing of its shape' if m is None else m[0], size))
        measured[name] = m
        digests[name] = hashlib.sha256(''.join(files.get(f, '') for f in FILE_NAMES).encode('utf-8')).hexdigest()
    by_digest = {}
    for name in names:
        if name in digests:
            by_digest.setdefault(digests[name], []).append(name)
    problems += ['identical: %s' % ', '.join(group) for group in by_digest.values() if len(group) > 1]
    for shape, _ in SIZES:
        mine = [(size, name) for name, s, size in listed if s == shape and name in texts]
        for (a, na), (b, nb) in zip(mine, mine[1:]):
            if not a < b:
                problems.append('grow: %s is named %d, %s %d' % (na, a, nb, b))
            ba = sum(len(t) for t in texts[na].values())
            bb = sum(len(t) for t in texts[nb].values())
            if not ba < bb:
                problems.append('grow: %s has %d bytes, %s %d' % (na, ba, nb, bb))
        if shape in ('depth', 'unused'):
            problems += ['nesting: %s nests %d calls, past %d' % (n, s, MAX_INLINES) for s, n in mine if s > MAX_INLINES]
    for name, shape, size in listed:
        if shape == 'dup':
            twin = 'depth_%d' % size
            a, b = measured.get(name), measured.get(twin)
            if a is None or b is None or a[1] != b[1]:
                problems.append('matched: %s keeps %s reads a site, %s %s' % (name, a and a[1], twin, b and b[1]))
    mp = out / 'manifest.json'
    try:
        m = json.loads(mp.read_text(encoding='utf-8'))
        rows = [(p['name'], p['shape'], p['size'], p['files']) for p in m['programs']]
    except (OSError, ValueError, KeyError, TypeError):
        rows = None
    if rows != [(n, s, z, FILE_NAMES) for n, s, z in listed]:
        problems.append('manifest: %s does not list the programs and their files' % mp.name)
    return problems


def compare(a, b):
    """The files of two trees that differ, `differs: <path>`, byte for byte, the file lists included."""
    a, b = pathlib.Path(a), pathlib.Path(b)
    fa = sorted(str(p.relative_to(a)) for p in a.rglob('*') if p.is_file())
    fb = sorted(str(p.relative_to(b)) for p in b.rglob('*') if p.is_file())
    out = ['differs: %s' % f for f in sorted(set(fa) ^ set(fb))]
    out += ['differs: %s' % f for f in fa if f in set(fb) and (a / f).read_bytes() != (b / f).read_bytes()]
    return out


def listed():
    return [(name, shape, size) for name, shape, size, _, _, _ in programs()]


# ---------------------------------------------------------------- the self-test


def self_test():
    wrong = []
    scratch = pathlib.Path(tempfile.mkdtemp(prefix='perf-gen-'))
    try:
        good = scratch / 'a'
        write(good)
        want = listed()
        if len(want) != sum(len(s) for _, s in SIZES) or len({n for n, _, _ in want}) != len(want):
            wrong.append('the list: %d programs, not one a shape and size' % len(want))
        problems = check(good, want)
        wrong += ['the generated tree: ' + p for p in problems]
        seeds = ('0', '1')
        for seed in seeds:
            other = scratch / ('seed' + seed)
            env = dict(os.environ, PYTHONHASHSEED=seed)
            r = subprocess.run([sys.executable, '-s', '-B', str(pathlib.Path(__file__).resolve()), 'generate',
                                str(other)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)
            if r.returncode != 0:
                wrong.append('generate under PYTHONHASHSEED=%s: exit %d %s' % (seed, r.returncode,
                                                                              r.stderr.decode()[-200:]))
                continue
            wrong += ['determinism, PYTHONHASHSEED=%s: %s' % (seed, d) for d in compare(good, other)]

        planted = []

        def plant(label, kind, mutate, against=None):
            planted.append(label)
            t = scratch / ('plant-' + label)
            shutil.copytree(good, t)
            mutate(t / 'src', t)
            found = compare(good, t) if against == 'compare' else check(t, want)
            if not any(p.startswith(kind + ':') for p in found):
                wrong.append('plant %s: no %s problem caught (%s)' % (label, kind, '; '.join(found) or 'none'))
            shutil.rmtree(t)

        def edit(path, old, new):
            text = path.read_text(encoding='utf-8')
            if old not in text:
                wrong.append('plant: %s holds no %r' % (path.name, old))
            path.write_text(text.replace(old, new, 1), encoding='utf-8')

        plant('missing', 'missing', lambda s, t: shutil.rmtree(s / 'kept_4'))
        plant('stray', 'stray', lambda s, t: shutil.copytree(s / 'kept_4', s / 'kept_5'))
        plant('twice', 'identical', lambda s, t: [shutil.copy(p, s / 'typeonly_64' / p.name)
                                                   for p in (s / 'typeonly_8').iterdir()])
        plant('empty', 'empty', lambda s, t: (s / 'unused_16' / 'Main.scala').write_text(''))
        plant('cut', 'size', lambda s, t: edit(s / 'depth_32' / 'Lib.scala',
                                               '  inline def d31: Int = this.d30 + this.n\n', ''))
        plant('flat', 'grow', lambda s, t: edit(s / 'kept_1' / 'Lib.scala', '  opaque type T = Int\n',
                                                '  opaque type T = Int\n' + '  // padding\n' * 400))
        plant('unmatched', 'matched', lambda s, t: edit(s / 'dup_16' / 'Lib.scala', ' + x\n', '\n'))
        plant('site', 'sites', lambda s, t: edit(s / 'unused_8' / 'Sites3.scala',
                                                 '    Trace.mix(24 + receiver().u7(new Link(null)))\n', ''))
        plant('package', 'package', lambda s, t: edit(s / 'dup_8' / 'Sites5.scala', 'package dup_8\n',
                                                      'package dup_9\n'))
        plant('path', 'path', lambda s, t: edit(s / 'typeonly_1' / 'Lib.scala', 'object Trace:\n',
                                                '// /ho' 'me/someone/x\nobject Trace:\n'))
        plant('manifest', 'manifest', lambda s, t: (t / 'manifest.json').write_text(
            json.dumps({'programs': json.loads((t / 'manifest.json').read_text())['programs'][1:]})))
        plant('byte', 'differs', lambda s, t: edit(s / 'depth_8' / 'Main.scala', 'checksum', 'checksun'), 'compare')
        plant('file', 'differs', lambda s, t: (s / 'depth_8' / 'Sites0.scala').unlink(), 'compare')
        # nesting past scalac's limit: a depth program of 33 levels, held to its own name
        planted.append('deep')
        t = scratch / 'plant-deep'
        shutil.copytree(good, t)
        lib = (t / 'src' / 'depth_32' / 'Lib.scala')
        edit(lib, '  inline def d31: Int = this.d30 + this.n\n',
             '  inline def d31: Int = this.d30 + this.n\n  inline def d32: Int = this.d31 + this.n\n')
        deep = [(n, s, 33 if n == 'depth_32' else z) for n, s, z in want]
        if not any(p.startswith('nesting:') for p in check(t, deep)):
            wrong.append('plant deep: no nesting problem caught')
        shutil.rmtree(t)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if wrong:
        for w in wrong:
            print('perf/gen.py self-test: ' + w, file=sys.stderr)
        print('perf/gen.py self-test: WRONG, %d problems' % len(wrong))
        sys.exit(2)
    print('perf/gen.py self-test: ok: %d programs of %d shapes, %d files each, byte-identical in three generations '
          '(this process, PYTHONHASHSEED=%s), every check clean, %d plants caught (%s)'
          % (len(want), len(SIZES), len(FILE_NAMES), ' and '.join(seeds), len(planted), ', '.join(planted)))


def main():
    args = sys.argv[1:]
    if args in (['-h'], ['--help']):
        print(__doc__)
        return
    if args == ['--list']:
        for name, shape, size, _, _, phrase in programs():
            print('%s\t%s\t%d\t%s' % (name, shape, size, phrase))
        return
    if args == ['--self-test']:
        self_test()
        return
    if len(args) == 2 and args[0] == 'generate' and not args[1].startswith('-'):
        progs = write(args[1])
        problems = check(args[1], [(n, s, z) for n, s, z, _, _, _ in progs])
        if problems:
            for p in problems:
                print('gen.py: ' + p, file=sys.stderr)
            sys.exit(1)
        print('%d programs of %d shapes, %d sites each, in %s' % (len(progs), len(SIZES), SITES,
                                                                  pathlib.Path(args[1]) / 'src'))
        return
    print('usage: gen.py --list | generate <dir> | --self-test', file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
