#!/usr/bin/env python3
"""tests/inline-bindings/gen.py <dir>: writes the cells of the two tables of an inline method of a static object
called through a receiver, each cell a library file and a client file, into <dir> (a directory under out/, new or
one this script wrote before: it holds the mark file MARK, and each table's src/ and manifest.json are written
again whole; the records and the judge's outputs beside them are left as they are):

  <dir>/where/src/<cell>/{Lib,Main}.scala, <dir>/where/manifest.json        1,285 cells, 6 legs each: 7,710
  <dir>/receiver/src/<cell>/{Lib,Main}.scala, <dir>/receiver/manifest.json  487 cells, 12 legs each: 5,844

A cell's package is its name. A leg is a build (whole: the two files in one compile; products: the library built
first and the client against its products; scalacjar and teqjar: the client against the library's jar written by
scalac or by teq) on a target (jvm, js, interp); manifest.json names the cells, the builds, the targets, scalac's
four oracles (JVM and Scala.js, each whole and with the library apart) and the doc of every axis, the coverage
judge.py checks the records against.

The where table: WHERE in an inline body a reference to the class's `this` stands. dotty makes the proxy of the
inline method's class's `this` from every leaf of the stored body (This, Ident, TypeTree: Inliner.registerLeaf over
rhsToInline, before any reduction), wherever it stands: a lambda, a local def, a local class's method, an anonymous
class, a by-name argument, a lazy val's initialiser, a local def's default, a guard and a case body, a try's finally,
a nested inline call's argument and body, a comprehension's map and filter. A read by the object's name (`O.n`) is
no `this`: each position has that twin. The receiver is impure (a lazy val with an effect, a block, a def's call) or
pure (a local val, the object itself); the object (or the trait it extends) declares an opaque type or not, and runs
an initialiser or not. Five programs of programs/ are cells of it: anchors/ (anc_) and review/ (rev_), each split
at its entry into a library and an entry `Main`.

The receiver table: WHAT the body reads, through which receiver.
  receiver  a  H.key holding O            b  H.key holding null
            c  local val from H.key (O)   cn local val from H.key (null)
            d  block with effect -> O     dn block with effect -> null
            e  def call with effect -> O  en def call with effect -> null
            f  lazy val with effect -> O  fn lazy val with effect -> null
            g  O itself (control)
  object    own    O declares `opaque type X = Int`, inline def in O
            plain  O declares `type X = Int` (transparent), inline def in O
            topq   trait T declares `opaque type X = Int` and the inline def, O extends T
            tplain trait T declares `type X = Int` and the inline def, O extends T
  body      n (a val), d (a def), x (a val of type X used as Int), this (`me` returns this, client reads .n),
            inner (a nested object's val, Inner.v); and over an object with an initialiser and one without, a body
            that refers to no `this` (none), one that refers to it in a type alone (tytype), one in a tree (tytree):
            dotty makes the proxy of the class's `this` only where the body refers to it (registerType,
            computeThisBindings)
Three programs of programs/receiver-anchors/ are cells of it (anc_), verbatim but for their package line.
"""
import json
import pathlib
import shutil
import sys

PROGRAMS = pathlib.Path(__file__).resolve().parent / 'programs'
MARK = '.inline-bindings-cells'
TARGETS = ['jvm', 'js', 'interp']
ORACLES = ['jvm-whole', 'jvm-apart', 'sjs-whole', 'sjs-apart']


def put(src, pkg, lib, main):
    d = src / pkg
    d.mkdir(exist_ok=True)
    (d / 'Lib.scala').write_text(lib, encoding='utf-8')
    (d / 'Main.scala').write_text(main, encoding='utf-8')


# ---------------------------------------------------------------- the where table

W_RECEIVERS = {'f': 'H.lz, a lazy val with an effect', 'd': '{ println("effect"); H.key }, a block',
               'e': 'H.mk, a def call with an effect', 'c': 'a local val holding O', 'g': 'O itself'}
W_OBJECTS = {'own': 'O declares an opaque type and the inline def',
             'plain': 'O declares a transparent alias (its this elided)',
             'topq': 'trait T declares an opaque type and the inline def; O extends T',
             'tplain': 'trait T declares a transparent alias and the inline def; O extends T'}
W_INITS = {'init': 'O runs an initialiser (println, val n)', 'noinit': 'no initialiser (n a def)'}
W_BUILDS = ['whole', 'products']

# position: body with {r} for the read (bare `n`, or `O.n` in the by-name twin); doc
W_POSITIONS = {
    'direct': ('{r}', 'the read itself'),
    'lambda': ('(() => {r})()', 'in a lambda'),
    'localdef': ('{ def f = {r}; f }', 'in a local def'),
    'localclass': ('{ class L { def run = {r} }; new L().run }', 'in a local class\'s method'),
    'anon': ('(new V { def v = {r} }).v', 'in an anonymous class'),
    'byname': ('U.byName({r})', 'in a by-name argument'),
    'lazyinit': ('{ lazy val z = {r}; z }', 'in a lazy val\'s initialiser'),
    'default': ('{ def f(x: Int = {r}) = x; f() }', 'in a local def\'s default argument'),
    'guard': ('(1: Int) match { case _ if {r} > 0 => 1; case _ => 0 }', 'in a pattern guard'),
    'casebody': ('(1: Int) match { case _ => {r} }', 'in a case body'),
    'finally': ('{ var x = 0; try x = 1 finally x = {r}; x }', 'in a try\'s finally'),
    'inlinearg': ('U.inl({r})', 'in a nested inline call\'s argument'),
    'inlinebody': ('helper', 'in a nested inline call\'s body (an inline def of the class reading the member)'),
    'formap': ('(for x <- List(1) yield x + {r}).head', 'in a comprehension\'s map'),
    'forfilter': ('(for x <- List(1) if x < {r} yield x).head', 'in a comprehension\'s filter'),
    'branch': ('inline if false then {r} else 7', 'in an inline if\'s branch not taken'),
}
W_READS = {'bare': 'n', 'named': 'O.n'}


def w_h_member(recv):
    if recv == 'e':
        return '  def mk: O.type = { println("mk"); O }'
    if recv == 'f':
        return '  lazy val lz: O.type = { println("lz"); O }'
    return '  val key: O.type = O'


def w_lib_source(pkg, recv, obj, pos, read, init):
    body = W_POSITIONS[pos][0].replace('{r}', W_READS[read])
    helper_read = W_READS[read]
    alias = 'opaque type X = Int' if obj in ('own', 'topq') else 'type X = Int'
    n = '  val n: Int = 20' if init == 'init' else '  def n: Int = 20'
    ms = ['  ' + alias, n, '  inline def helper: Int = ' + helper_read, '  inline def get: Int = ' + body]
    loud = ['  println("init O")'] if init == 'init' else []
    lines = ['package ' + pkg, '', 'trait V:', '  def v: Int', '', 'object U:',
             '  def byName(x: => Int): Int = x', '  inline def inl(x: Int): Int = x', '']
    if obj in ('own', 'plain'):
        lines += ['object O:'] + loud + ms
    else:
        lines += ['trait T:'] + ms + ['', 'object O extends T:'] + (loud or ['  def e: Int = 0'])
    lines += ['', 'object H:', '  println("init H")', w_h_member(recv), '']
    return '\n'.join(lines)


def w_main_source(pkg, recv):
    call = {'f': 'println(H.lz.get)', 'd': 'println({ println("effect"); H.key }.get)', 'e': 'println(H.mk.get)',
            'c': 'val a: O.type = H.key; println(a.get)', 'g': 'println(O.get)'}[recv]
    lines = ['package ' + pkg, '', 'object Main:', '  def main(args: Array[String]): Unit =', '    println("start")']
    lines += ['    ' + s.strip() for s in call.split(';')] + ['    println("end")', '']
    return '\n'.join(lines)


def w_anchor(name):
    """A program of programs/anchors/ split into its library (everything but the entry) and an entry `Main`."""
    text = (PROGRAMS / 'anchors' / name / 'Main.scala').read_text(encoding='utf-8')
    head, _, entry = text.partition('@main def run(): Unit =\n')
    pkg = 'anc_' + name
    lib = 'package %s\n\n%s' % (pkg, head)
    main = 'package %s\n\nobject Main:\n  def main(args: Array[String]): Unit =\n%s' % (
        pkg, ''.join('  ' + l + '\n' for l in entry.rstrip('\n').split('\n')))
    return pkg, lib, main


# programs/review/: ten measured cases of canElideThis and computeThisBindings in three programs, as written, each
# split at its entry object into a library and an entry `Main`.
W_REVIEW = {'conditions': ('Conditions.scala', 'Conditions'), 'elision': ('Elision.scala', 'Elision'),
            'package': ('Package.scala', 'PackageProbe')}


def w_review_anchor(name):
    path, entry = W_REVIEW[name]
    text = (PROGRAMS / 'review' / path).read_text(encoding='utf-8')
    marker = 'object %s:\n' % entry
    head, sep, rest = text.partition(marker)
    if not sep:
        sys.exit('gen.py: programs/review/%s has no %r' % (path, marker))
    pkg = 'rev_' + name
    return pkg, 'package %s\n\n%s' % (pkg, head), 'package %s\n\nobject Main:\n%s' % (pkg, rest)


def where(src):
    cells = []
    for name in ('capture_min', 'recursive_two'):
        pkg, lib, mainsrc = w_anchor(name)
        put(src, pkg, lib, mainsrc)
        cells.append({'id': pkg, 'recv': 'anchor', 'obj': 'anchor', 'body': name})
    for name in W_REVIEW:
        pkg, lib, mainsrc = w_review_anchor(name)
        put(src, pkg, lib, mainsrc)
        cells.append({'id': pkg, 'recv': 'anchor', 'obj': 'anchor', 'body': 'review:' + name})
    for recv in W_RECEIVERS:
        for obj in W_OBJECTS:
            for init in W_INITS:
                for pos in W_POSITIONS:
                    for read in W_READS:
                        pkg = 'w_%s_%s_%s_%s_%s' % (recv, obj, init, pos, read)
                        put(src, pkg, w_lib_source(pkg, recv, obj, pos, read, init), w_main_source(pkg, recv))
                        cells.append({'id': pkg, 'recv': recv, 'obj': obj, 'body': '%s/%s/%s' % (pos, read, init)})
    docs_body = {'%s/%s/%s' % (p, r, i): '%s, read %s; %s' % (W_POSITIONS[p][1], W_READS[r], W_INITS[i])
                 for p in W_POSITIONS for r in W_READS for i in W_INITS}
    docs_body.update({'capture_min': 'a local class reading the object\'s val in the closure an inline def returns, '
                                     'through a lazy receiver (programs/anchors/capture_min)',
                      'recursive_two': 'two objects\' inline defs calling each other to a depth, through a block '
                                       'receiver (programs/anchors/recursive_two)'})
    docs_body.update({'review:' + n: 'canElideThis\'s cases, programs/review/' + W_REVIEW[n][0] for n in W_REVIEW})
    return {'cells': cells, 'builds': W_BUILDS, 'targets': TARGETS, 'oracles': ORACLES,
            'binaries': ['master', 'head'],
            'docs': {'receiver': W_RECEIVERS, 'object': W_OBJECTS, 'body': docs_body}}


# ---------------------------------------------------------------- the receiver table

R_RECEIVERS = ['a', 'b', 'c', 'cn', 'd', 'dn', 'e', 'en', 'f', 'fn', 'g']
R_OBJECTS = ['own', 'plain', 'topq', 'tplain']
R_BODIES = ['n', 'd', 'x', 'this', 'inner']
R_BUILDS = ['whole', 'products', 'scalacjar', 'teqjar']

R_RECEIVER_DOC = {
    'a': 'H.key, a val of an object with an init effect, holding O',
    'b': 'H.key holding null.asInstanceOf[O.type]',
    'c': 'local val a: O.type = H.key (O); a.m',
    'cn': 'local val a: O.type = H.key (null); a.m',
    'd': '{ println("effect"); H.key }.m, H.key holding O',
    'dn': '{ println("effect"); H.key }.m, H.key holding null',
    'e': 'H.mk.m, def mk = { println("mk"); O }',
    'en': 'H.mk.m, def mk = { println("mk"); null }',
    'f': 'H.lz.m, lazy val lz = { println("lz"); O }',
    'fn': 'H.lz.m, lazy val lz = { println("lz"); null }',
    'g': 'O.m, the object itself (control)',
}
R_OBJECT_DOC = {
    'own': 'O declares opaque type X = Int and the inline def',
    'plain': 'O declares type X = Int (transparent) and the inline def',
    'topq': 'trait T declares opaque type X = Int and the inline def; O extends T',
    'tplain': 'trait T declares type X = Int (transparent) and the inline def; O extends T',
}
R_BODY_DOC = {
    'n': 'inline def get: Int = n (a val)',
    'd': 'inline def get: Int = d (a def)',
    'x': 'inline def get: Int = xv (val xv: X = 44, used as Int)',
    'this': 'inline def me: O.type = this (T in a trait); client reads .me.n',
    'inner': 'inline def get: Int = Inner.v (nested object, init effect)',
}

R_NULL = 'null.asInstanceOf[O.type]'


def r_h_member(recv):
    holds_null = recv in ('b', 'cn', 'dn', 'en', 'fn')
    value = R_NULL if holds_null else 'O'
    if recv in ('e', 'en'):
        return '  def mk: O.type = { println("mk"); %s }' % value
    if recv in ('f', 'fn'):
        return '  lazy val lz: O.type = { println("lz"); %s }' % value
    return '  val key: O.type = %s' % value


def r_inline_def(obj, body):
    if body == 'this':
        return '  inline def me: %s = this' % ('O.type' if obj in ('own', 'plain') else 'T')
    rhs = {'n': 'n', 'd': 'd', 'x': 'xv', 'inner': 'Inner.v'}[body]
    return '  inline def get: Int = %s' % rhs


def r_members(obj, body):
    alias = 'opaque type X = Int' if obj in ('own', 'topq') else 'type X = Int'
    return [
        '  ' + alias,
        '  val n: Int = 42',
        '  def d: Int = 43',
        '  val xv: X = 44',
        '  object Inner:',
        '    println("init Inner")',
        '    val v: Int = 45',
        r_inline_def(obj, body),
    ]


def r_lib_source(pkg, recv, obj, body):
    lines = ['package ' + pkg, '']
    if obj in ('own', 'plain'):
        lines += ['object O:', '  println("init O")'] + r_members(obj, body)
    else:
        lines += ['trait T:'] + r_members(obj, body) + ['', 'object O extends T:', '  println("init O")']
    lines += ['', 'object H:', '  println("init H")', r_h_member(recv), '']
    return '\n'.join(lines)


def r_main_source(pkg, recv, body):
    call = 'me.n' if body == 'this' else 'get'
    if recv in ('a', 'b'):
        stmts = ['println(H.key.%s)' % call]
    elif recv in ('c', 'cn'):
        stmts = ['val a: O.type = H.key', 'println(a.%s)' % call]
    elif recv in ('d', 'dn'):
        stmts = ['println({ println("effect"); H.key }.%s)' % call]
    elif recv in ('e', 'en'):
        stmts = ['println(H.mk.%s)' % call]
    elif recv in ('f', 'fn'):
        stmts = ['println(H.lz.%s)' % call]
    else:
        stmts = ['println(O.%s)' % call]
    lines = ['package ' + pkg, '', 'object Main:', '  def main(args: Array[String]): Unit =',
             '    println("start")'] + ['    ' + s for s in stmts] + ['    println("end")', '']
    return '\n'.join(lines)


# A body that refers to no `this`, one that refers to it in a type alone, one in a tree, over an object with an
# initialiser and one without. dotty makes the proxy of the class's `this` only where the body refers to it
# (registerType, computeThisBindings).
R_NEW_BODIES = ['none', 'tytype', 'tytree']
R_INITS = ['init', 'noinit']
R_NEW_BODY_DOC = {
    'none': 'inline def get: Int = 46 (refers to no this)',
    'tytype': 'inline def get: Int = { val s: Option[this.type] = None; 47 } (this in a type alone)',
    'tytree': 'inline def get: Int = if this eq null then -1 else 48 (this in a tree)',
}
R_INIT_DOC = {
    'init': 'the object (or its trait) runs an initialiser: println("init O") and val n: Int = 42',
    'noinit': 'no initialiser: types and defs alone',
}


def r_new_inline_def(body):
    return {
        'none': '  inline def get: Int = 46',
        'tytype': '  inline def get: Int = { val s: Option[this.type] = None; 47 }',
        'tytree': '  inline def get: Int = if this eq null then -1 else 48',
    }[body]


def r_lib_source_new(pkg, recv, obj, body, init):
    alias = 'opaque type X = Int' if obj in ('own', 'topq') else 'type X = Int'
    own = ['  ' + alias, '  def d: Int = 43'] + (['  val n: Int = 42'] if init == 'init' else []) + [r_new_inline_def(body)]
    loud = ['  println("init O")'] if init == 'init' else []
    lines = ['package ' + pkg, '']
    if obj in ('own', 'plain'):
        lines += ['object O:'] + loud + own
    else:
        lines += ['trait T:'] + own + ['', 'object O extends T:'] + (loud or ['  def e: Int = 0'])
    lines += ['', 'object H:', '  println("init H")', r_h_member(recv), '']
    return '\n'.join(lines)


R_ANCHORS = ['own_opaque_nullcast', 'local_null', 'block_null']


def receiver(src):
    cells = []
    for recv in R_RECEIVERS:
        for obj in R_OBJECTS:
            for body in R_BODIES:
                pkg = 'c_%s_%s_%s' % (recv, obj, body)
                put(src, pkg, r_lib_source(pkg, recv, obj, body), r_main_source(pkg, recv, body))
                cells.append({'id': pkg, 'recv': recv, 'obj': obj, 'body': body})
    for name in R_ANCHORS:
        pkg = 'anc_' + name
        texts = []
        for f in ('Lib.scala', 'Main.scala'):
            text = (PROGRAMS / 'receiver-anchors' / name / f).read_text(encoding='utf-8')
            if not text.startswith('package probe\n'):
                sys.exit('gen.py: programs/receiver-anchors/%s/%s does not start with package probe' % (name, f))
            texts.append('package ' + pkg + '\n' + text[len('package probe\n'):])
        put(src, pkg, *texts)
        cells.append({'id': pkg, 'recv': 'anchor', 'obj': 'anchor', 'body': name})
    for recv in R_RECEIVERS:
        for obj in R_OBJECTS:
            for body in R_NEW_BODIES:
                for init in R_INITS:
                    pkg = 'c_%s_%s_%s_%s' % (recv, obj, body, init)
                    put(src, pkg, r_lib_source_new(pkg, recv, obj, body, init), r_main_source(pkg, recv, body))
                    cells.append({'id': pkg, 'recv': recv, 'obj': obj, 'body': body + '/' + init})
    return {
        'cells': cells,
        'builds': R_BUILDS,
        'targets': TARGETS,
        'oracles': ORACLES,
        'binaries': ['master', 'head'],
        'docs': {'receiver': R_RECEIVER_DOC, 'object': R_OBJECT_DOC,
                 'body': {**R_BODY_DOC, **{b + '/' + i: R_NEW_BODY_DOC[b] + '; ' + R_INIT_DOC[i]
                                          for b in R_NEW_BODIES for i in R_INITS}}},
    }


# ---------------------------------------------------------------- the tables

# name, maker, cells, legs per binary
TABLES = [('where', where, 1285, 7710), ('receiver', receiver, 487, 5844)]


def main():
    if sys.argv[1:] in (['-h'], ['--help']):
        print(__doc__)
        return
    if len(sys.argv) != 2 or sys.argv[1].startswith('-'):
        print('usage: gen.py <dir>', file=sys.stderr)
        sys.exit(2)
    out = pathlib.Path(sys.argv[1])
    if out.exists() and any(out.iterdir()) and not (out / MARK).is_file():
        sys.exit('gen.py: %s is neither new nor written by gen.py (no %s): not written' % (out, MARK))
    out.mkdir(parents=True, exist_ok=True)
    (out / MARK).write_text('the cells of tests/inline-bindings/gen.py\n', encoding='utf-8')
    for name, make, want_cells, want_legs in TABLES:
        table = out / name
        if (table / 'src').exists():
            shutil.rmtree(table / 'src')
        (table / 'src').mkdir(parents=True)
        manifest = make(table / 'src')
        manifest['table'] = name
        ids = [c['id'] for c in manifest['cells']]
        if len(ids) != len(set(ids)):
            sys.exit('gen.py: %s: a cell name twice' % name)
        legs = len(ids) * len(manifest['builds']) * len(manifest['targets'])
        if (len(ids), legs) != (want_cells, want_legs):
            sys.exit('gen.py: %s: %d cells and %d legs, not %d and %d' % (name, len(ids), legs, want_cells, want_legs))
        written = sorted(p.name for p in (table / 'src').iterdir())
        if written != sorted(ids):
            sys.exit('gen.py: %s: src/ holds other directories than the cells' % name)
        (table / 'manifest.json').write_text(json.dumps(manifest, indent=1) + '\n', encoding='utf-8')
        print('%s: %d cells, %d legs per binary' % (name, len(ids), legs))


if __name__ == '__main__':
    main()
