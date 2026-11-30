#!/usr/bin/env python3
"""tests/using-second-try/gen.py <out dir>: the cells of a using clause's failed search tried again, as dotty's
implicitArgs tries it (Typer.scala 4544-4568 at 3.8.4: after a failed search, an ambiguity or a formal not fully
defined without a default, the search is made again where the prototype deepens and `constrainResult` holds with it).

Each cell is one program, `<out>/cells/<name>/Test.scala`, and a line of `<out>/cells.tsv`. The table is generated
over three dimensions:
  the failure  amb    two givens apply while the type parameter is open (an ambiguity);
               undef  the one given stands in the companion of the argument's class, which an open type parameter
                      leaves out of the implicit scope (a formal not fully defined, no default);
               dflt   the ambiguity of `amb`, the using parameter with a default;
               found  one given applies at once;
  the later list   none (the clause's arguments are all there is), right (an argument of the receiver's type), other
                   (an argument of another type), wider (a wider number);
  the form     sel      a selection on an extension's receiver, `r.m(y)`;
               direct   the extension's direct call, `m(r)(y)`;
               ordinary an ordinary method with a leading using clause, `f(r)(y)`;
               between  a using clause between two explicit lists, `g(r)(y)`.
The undef failure takes its own receiver class and no wider number. The call stands under `println` (an overloaded
method's argument: no expected type); the expected type's dimension (`e-<setting>-*`, the bottom of `constrainResult`,
ProtoTypes.scala 103-104: the clauses the lists leave against the call's expected type) puts it under String (the
result's own type), Any, Unit, a non-overloaded method's parameter, and a type variable, the result read at once or
later. Programs of their own follow as rows (`probe-*`):
the shapes above on the std's type classes, and the prototype's levels (`constrainResult` at every level of the
deepened prototype, ProtoTypes.scala 86-111: clause `ci + j` against the call's list `j`, of one kind, zipped up to the
shorter, down to a type clause)."""
import os, sys

KINDS = ('amb', 'undef', 'dflt', 'found')
LATER = ('none', 'right', 'other', 'wider')
FORMS = ('sel', 'direct', 'ordinary', 'between')

SH = """trait Sh[T] { def s(t: T): String }
"""
GIVENS = {
    'amb': 'given Sh[Int] with { def s(t: Int) = "int" + t }\ngiven Sh[String] with { def s(t: String) = "str" + t }\ngiven Sh[Long] with { def s(t: Long) = "long" + t }\n',
    'undef': 'final case class B(i: Int)\nobject B { given Sh[B] with { def s(t: B) = "b" + t.i } }\n',
    'dflt': 'given Sh[Int] with { def s(t: Int) = "int" + t }\ngiven Sh[String] with { def s(t: String) = "str" + t }\ngiven Sh[Long] with { def s(t: Long) = "long" + t }\nobject Fallback { def sh[T]: Sh[T] = new Sh[T] { def s(t: T) = "dflt" + t } }\n',
    'found': 'given Sh[Int] with { def s(t: Int) = "int" + t }\n',
}


def using(kind):
    return 'using s: Sh[T] = Fallback.sh[T]' if kind == 'dflt' else 'using s: Sh[T]'


def defs(kind, form, later):
    u = using(kind)
    if form in ('sel', 'direct'):
        if later == 'none':
            return f'extension [T]({u})(x: T) def m0: String = s.s(x)\n'
        return f'extension [T]({u})(x: T) def m(y: T): String = s.s(x) + "|" + s.s(y)\n'
    if form == 'ordinary':
        if later == 'none':
            return f'def f0[T]({u})(x: T): String = s.s(x)\n'
        return f'def f[T]({u})(x: T)(y: T): String = s.s(x) + "|" + s.s(y)\n'
    if later == 'none':
        return f'def g0[T](x: T)({u}): String = s.s(x)\n'
    return f'def g[T](x: T)({u})(y: T): String = s.s(x) + "|" + s.s(y)\n'


def call(kind, form, later):
    r = 'B(1)' if kind == 'undef' else '1'
    y = {'right': 'B(2)' if kind == 'undef' else '2', 'other': '3' if kind == 'undef' else '"-"', 'wider': '2L'}.get(later)
    if form == 'sel':
        return f'{r}.m0' if later == 'none' else f'{r}.m({y})'
    if form == 'direct':
        return f'm0({r})' if later == 'none' else f'm({r})({y})'
    if form == 'ordinary':
        return f'f0({r})' if later == 'none' else f'f({r})({y})'
    return f'g0({r})' if later == 'none' else f'g({r})({y})'


# The expected type's settings: the definitions they add and the main body over the call.
SETTINGS = {
    'string': ('', 'val e0: String = {c}; println(e0)'),
    'any': ('', 'val e0: Any = {c}; println(e0)'),
    'unit': ('', 'val e0: Unit = {c}; println("unit")'),
    'param': ('def show0(s0: String): String = s0\n', 'println(show0({c}))'),
    'tvar': ('def id0[A](a: A): A = a\n', 'val e0: String = id0({c}); println(e0)'),
    'tvar-later': ('def id0[A](a: A): A = a\n', 'val e0 = id0({c}); val e1: String = e0; println(e1)'),
}


def under(setting, defs_text, c):
    more, body = SETTINGS[setting]
    return defs_text + more + '@main def run(): Unit = { ' + body.format(c=c) + ' }\n'


def cells():
    out = []
    for kind in KINDS:
        for later in LATER:
            if kind == 'undef' and later == 'wider':
                continue
            for form in FORMS:
                text = SH + GIVENS[kind] + defs(kind, form, later) + f'@main def run(): Unit = println({call(kind, form, later)})\n'
                out.append((f'u-{kind}-{later}-{form}', text))
                for setting in SETTINGS:
                    out.append((f'e-{setting}-{kind}-{later}-{form}', under(setting, SH + GIVENS[kind] + defs(kind, form, later), call(kind, form, later))))
    return out


AMB = SH + GIVENS['amb']

PROBES = {
    # p07: a using clause before the receiver, an Ordering the std's givens make ambiguous.
    'probe-p07-ordering': 'extension [T](using o: Ordering[T])(x: T) def mx(y: T): T = o.max(x, y)\n'
                          '@main def run(): Unit = { println(1.mx(2)); println("a".mx("b")) }\n',
    # r02: a program's own type class, two givens, two lists.
    'probe-r02-two-lists': SH + GIVENS['amb'] + 'extension [T](using s: Sh[T])(x: T) def shWith(y: T): String = s.s(x) + s.s(y)\n'
                           '@main def run(): Unit = { println(1.shWith(2)); println("a".shWith("b")) }\n',
    # r04: the later list of a wider number.
    'probe-r04-wider': 'extension [T](using o: Ordering[T])(x: T) def mx(y: T): T = o.max(x, y)\n'
                       '@main def run(): Unit = println(1.mx(2L))\n',
    # q01: a Mirror before the receiver, no later list.
    'probe-q01-mirror': 'import scala.deriving.Mirror\nfinal case class P(a: Int)\n'
                        'extension [T](using m: Mirror.ProductOf[T])(x: T) def arity: Int = x.asInstanceOf[Product].productArity\n'
                        '@main def run(): Unit = println(P(1).arity)\n',
    # q03: the type class's ambiguity with no later list.
    'probe-q03-no-later': SH + GIVENS['amb'] + 'extension [T](using s: Sh[T])(x: T) def sh: String = s.s(x)\n'
                          '@main def run(): Unit = println(1.sh)\n',
    # q13: the direct call form.
    'probe-q13-direct': 'extension [T](using o: Ordering[T])(x: T) def mx(y: T): T = o.max(x, y)\n'
                        '@main def run(): Unit = println(mx(1)(2))\n',
    # r01: a formal not fully defined, a later list.
    'probe-r01-notdefined': SH + GIVENS['undef'] + 'extension [T](using s: Sh[T])(x: T) def shSep(sep: String): String = s.s(x) + sep\n'
                            '@main def run(): Unit = println(B(1).shSep("-"))\n',
    # an other-type later list: `1.shSep("-")`, T fixed by "-".
    'probe-shsep': SH + GIVENS['amb'] + 'extension [T](using s: Sh[T])(x: T) def shSep(sep: String): String = s.s(x) + sep\n'
                   '@main def run(): Unit = println(1.shSep("-"))\n',
    # a level zips up to the shorter: a defaulted parameter the list leaves out, or a repeated one it does not reach.
    'probe-level-default': AMB + 'def f[T](using s: Sh[T])(x: T, z: Int = 0)(y: T): String = s.s(x) + z + s.s(y)\n'
                           '@main def run(): Unit = println(f(1)(2))\n',
    'probe-level-default-full': AMB + 'def f[T](using s: Sh[T])(x: T, z: Int = 0)(y: T): String = s.s(x) + z + s.s(y)\n'
                                '@main def run(): Unit = println(f(1, 5)(2))\n',
    'probe-level-repeated-short': AMB + 'def r[T](using s: Sh[T])(y: T, xs: Int*)(z: T): String = s.s(y) + xs.size + s.s(z)\n'
                                  '@main def run(): Unit = println(r(1)(2))\n',
    # the zip reaches a repeated parameter: the argument against the repeated formal.
    'probe-level-repeated-reached': AMB + 'def r[T](using s: Sh[T])(xs: T*)(y: T): String = xs.map(s.s).mkString(",") + "|" + s.s(y)\n'
                                    '@main def run(): Unit = println(r(1)(2))\n',
    'probe-level-repeated-later': AMB + 'def r[T](using s: Sh[T])(y: Int)(xs: T*): String = "" + y + "|" + xs.map(s.s).mkString(",")\n'
                                  '@main def run(): Unit = println(r(1)(2, 3))\n',
    # every level: the third clause's list fixes T, or a level that does not fit.
    'probe-level-deep-direct': AMB + 'def k[T](using s: Sh[T])(a: Int)(b: T)(c: Int): String = "" + a + s.s(b) + c\n'
                               '@main def run(): Unit = println(k(1)(2)(3))\n',
    'probe-level-deep-wider': AMB + 'def k[T](using s: Sh[T])(a: Int)(b: T)(c: Int): String = "" + a + s.s(b) + c\n'
                              '@main def run(): Unit = println(k(1)(2L)(3))\n',
    'probe-level-deep-sel': AMB + 'extension [T](using s: Sh[T])(x: Int) def h(b: T)(c: Int): String = "" + x + s.s(b) + c\n'
                            '@main def run(): Unit = println(1.h(2)(3))\n',
    'probe-level-deep-fun': AMB + 'extension [T](using s: Sh[T])(x: Int) def h(b: Int)(c: T): Int => String = (n: Int) => "" + x + b + s.s(c) + n\n'
                            '@main def run(): Unit = println(1.h(2)(3)(4))\n',
    # the levels stop at the type clause of an extension method's own type parameters.
    'probe-level-own-tparams': AMB + 'extension [T](using s: Sh[T])(x: Int) def h[U](b: Int)(c: T): Int => String = (n: Int) => "" + x + b + s.s(c) + n\n'
                               '@main def run(): Unit = println(1.h(2)(3)(4))\n',
    # no level reaches T: the lists fit their clauses and leave T open.
    'probe-level-open-direct': AMB + 'def h[T](using s: Sh[T])(a: Int)(b: Int)(c: T): String = "" + a + b + s.s(c)\n'
                               '@main def run(): Unit = println(h(1)(2)(3))\n',
    'probe-level-open-long': AMB + 'def h[T](using s: Sh[T])(a: Int)(b: Int)(c: T): String = "" + a + b + s.s(c)\n'
                             '@main def run(): Unit = println(h(1)(2)(3L))\n',
    'probe-level-open-sel': AMB + 'extension [T](using s: Sh[T])(x: Int) def h(b: Int)(c: T): String = "" + x + b + s.s(c)\n'
                            '@main def run(): Unit = println(1.h(2)(3))\n',
    # a level is of one kind: a second using clause takes the list after the next and skips it.
    'probe-level-using-twice': AMB + 'def f[T](using a: Sh[T])(using d: DummyImplicit)(x: T)(y: T): String = a.s(x) + "|" + a.s(y)\n'
                               '@main def run(): Unit = println(f(1)(2))\n',
    'probe-level-using-twice-deep': AMB + 'def f[T](using a: Sh[T])(using d: DummyImplicit)(x: T)(y: T)(z: Int): String = a.s(x) + "|" + a.s(y) + z\n'
                                    '@main def run(): Unit = println(f(1)(2)(3))\n',
    # the levels go on past the type clause where the using clause is the method's own, after it.
    'probe-level-after-tparams-sel': AMB + 'extension (x: Int) def h[U](using s: Sh[U])(a: U)(b: U): String = "" + x + s.s(a) + s.s(b)\n'
                                     '@main def run(): Unit = println(1.h(2)(3))\n',
    'probe-level-after-tparams-direct': AMB + 'extension (x: Int) def h[U](using s: Sh[U])(a: U)(b: U): String = "" + x + s.s(a) + s.s(b)\n'
                                        '@main def run(): Unit = println(h(1)(2)(3))\n',
    'probe-level-after-tparams-deep': AMB + 'extension (x: Int) def h[U](using s: Sh[U])(a: Int)(b: U)(c: Int): String = "" + x + a + s.s(b) + c\n'
                                      '@main def run(): Unit = println(1.h(2)(3)(4))\n',
    # a class's leading using clause: a creation, its universal apply, no later list; a case class's between two lists.
    'probe-level-ctor-new': AMB + 'class K[T](using s: Sh[T])(x: T)(y: T) { override def toString = s.s(x) + "|" + s.s(y) }\n'
                            '@main def run(): Unit = println(new K(1)(2))\n',
    'probe-level-ctor-apply': AMB + 'class K[T](using s: Sh[T])(x: T)(y: T) { override def toString = s.s(x) + "|" + s.s(y) }\n'
                              '@main def run(): Unit = println(K(1)(2))\n',
    'probe-level-ctor-none': AMB + 'class K0[T](using s: Sh[T])(x: T) { override def toString = s.s(x) }\n'
                             '@main def run(): Unit = println(new K0(1))\n',
    'probe-level-case-between': AMB + 'case class C[T](x: T)(using s: Sh[T])(y: T) { override def toString = s.s(x) + "|" + s.s(y) }\n'
                                '@main def run(): Unit = println(C(1)(2))\n',
    # the receiver as list 0 on other paths: two extensions of the name, an infix call, a right-associative operator.
    'probe-level-overloaded-sel': AMB + 'extension [T](using s: Sh[T])(x: Int) def h(b: T)(c: Int): String = "i" + x + s.s(b) + c\n'
                                  'extension [T](using s: Sh[T])(x: String) def h(b: T)(c: Int): String = "s" + x + s.s(b) + c\n'
                                  '@main def run(): Unit = println(1.h(2)(3))\n',
    'probe-level-infix-deep': AMB + 'extension [T](using s: Sh[T])(x: Int) def hh(b: T)(c: Int): String = "" + x + s.s(b) + c\n'
                              '@main def run(): Unit = println((1 hh 2)(3))\n',
    'probe-level-right-assoc': AMB + 'extension [T](using s: Sh[T])(x: Int) def +%:(y: T): String = "" + x + s.s(y)\n'
                               '@main def run(): Unit = println("a" +%: 1)\n',
    'probe-level-right-assoc-deep': AMB + 'extension [T](using s: Sh[T])(x: Int) def +%:(y: Int)(z: T): String = "" + x + y + s.s(z)\n'
                                    '@main def run(): Unit = println((2 +%: 1)(3))\n',
    'probe-level-using-list': AMB + 'def f[T](using s: Sh[T])(x: Int)(using d: DummyImplicit)(y: T): String = "" + x + s.s(y)\n'
                              '@main def run(): Unit = println(f(1)(using summon[DummyImplicit])(2))\n',
}


# The level cells scalac runs whose result is a String, under each expected type's setting.
LEVEL_RUNS = ('deep-direct', 'deep-sel', 'deep-fun', 'default', 'default-full', 'repeated-short', 'after-tparams-sel',
              'after-tparams-direct', 'after-tparams-deep', 'overloaded-sel', 'infix-deep', 'using-twice-deep')


def level_settings():
    out = []
    for name in LEVEL_RUNS:
        text = PROBES[f'probe-level-{name}']
        defs_text, rest = text.split('@main def run(): Unit = println(')
        for setting in SETTINGS:
            out.append((f'probe-level-{name}-e-{setting}', under(setting, defs_text, rest[:-2])))
    return out


# A selection, a direct call and an inline extension under the expected types String, Any, Unit and Int, a
# parameter's String, and a type variable's, read at once and later.
EXP_DEFS = (SH + 'given Sh[Int] with { def s(t: Int) = "int" + t }\ngiven Sh[String] with { def s(t: String) = "str" + t }\n'
            'extension [T](using s: Sh[T])(x: T) def m(y: T): String = s.s(x) + "|" + s.s(y)\n'
            'extension [T](using s: Sh[T])(x: T) inline def mi(y: T): String = s.s(x) + "|" + s.s(y)\n'
            'extension [T](using s: Sh[T])(x: T) def same(y: T): T = y\n'
            'def f[T](using s: Sh[T])(x: T)(y: T): String = s.s(x) + "|" + s.s(y)\n'
            'def show(s: String): Unit = println(s)\ndef id[A](a: A): A = a\n')
EXPECTED = {f'probe-expected-{n}': EXP_DEFS + '@main def run(): Unit =\n' + ''.join(f'  {x}\n' for x in body) for n, body in {
    't1': ('val r: String = 1.m(2)', 'println(r)'), 't2': ('println(1.m(2))',), 't3': ('show(f(1)(2))',),
    't4': ('val r: Any = f(1)(2)', 'println(r)'), 't5': ('val r = 1.m(2)', 'println(r)'), 't6': ('show(1.m(2))',),
    't7': ('val r: String = 1.mi(2)', 'println(r)'), 't8': ('val r: Unit = 1.m(2)', 'println(r)'),
    't13': ('val r: Int = 1.same(2)', 'println(r)'), 't14': ('val q = id(f(1)(2))', 'val s: String = q', 'println(s)'),
    't15': ('val q: String = id(f(1)(2))', 'println(q)'), 't16': ('val r: Any = 1.m(2)', 'println(r)'),
}.items()}


# A last clause whose result names its parameter (`y.type`): `normalize` leaves it a method type
# (`isResultDependent`), which the bottom compares as it is: below Any alone.
DEP_DEFS = (SH + 'given Sh[Int] with { def s(t: Int) = "int" + t }\ngiven Sh[String] with { def s(t: String) = "str" + t }\n'
            'def f[T](using s: Sh[T])(x: T)(y: T): y.type = y\ndef id[A](a: A): A = a\ndef sh(a: Any): String = "" + a\n')
DEPENDENT = {f'probe-dep-{n}': DEP_DEFS + '@main def run(): Unit = { ' + body + ' }\n' for n, body in {
    'none': 'println(f(1)(2))', 'int': 'val r: Int = f(1)(2); println(r)', 'any': 'val r: Any = f(1)(2); println(r)',
    'param-any': 'println(sh(f(1)(2)))', 'tvar': 'val q = id(f(1)(2)); println(q)',
    'tvar-int': 'val q: Int = id(f(1)(2)); println(q)', 'fun': 'val r: Int => Int = f(1)(2); println(r)',
}.items()}
DEPENDENT['probe-dep-control-tvar'] = (SH + 'given Sh[Int] with { def s(t: Int) = "int" + t }\ngiven Sh[String] with { def s(t: String) = "str" + t }\n'
                                       'def f[T](using s: Sh[T])(x: T)(y: T): T = y\ndef id[A](a: A): A = a\n'
                                       '@main def run(): Unit = { val q = id(f(1)(2)); println(q) }\n')


# A later argument that runs a given search of its own, typed ahead by the second try: the first failure's record stands
# where the try fails (`n-<kind>-<arg>-<shape>-<form>`). The shape `open` leaves T to no level, `fixes` gives it the
# argument's Int at level 1.
SEARCH_ARGS = {
    'summon': ('given Int = 2\n', 'summon[Int]'),
    'using': ('given Int = 2\ndef u0()(using i: Int): Int = i\n', 'u0()'),
    'bound': ('def cb[A: Ordering]: Int = 2\n', 'cb[Int]'),
}


def search_arg_cells():
    out = []
    for kind in ('amb', 'undef', 'dflt'):
        u = using(kind)
        r = 'B(1)' if kind == 'undef' else '1'
        rt = 'B' if kind == 'undef' else 'Int'
        for arg, (more, a) in SEARCH_ARGS.items():
            for shape in ('open', 'fixes'):
                p1 = rt if shape == 'open' else 'T'
                show = 's.s(x)' if shape == 'fixes' else '"x"'
                forms = {
                    'sel': (f'extension [T]({u})(x: {p1}) def m(y: Int): String = {show} + y\n', f'{r}.m({a})'),
                    'direct': (f'extension [T]({u})(x: {p1}) def m(y: Int): String = {show} + y\n', f'm({r})({a})'),
                    'ordinary': (f'def f[T]({u})(x: {p1})(y: Int): String = {show} + y\n', f'f({r})({a})'),
                    'between': (f'def g[T](w: Int)({u})(x: {p1})(y: Int): String = {show} + y\n', f'g(0)({r})({a})'),
                }
                for form, (d, c) in forms.items():
                    out.append((f'n-{kind}-{arg}-{shape}-{form}', SH + GIVENS[kind] + more + d + f'@main def run(): Unit = println({c})\n'))
    return out


# A by-name formal (`b-<place>-<form>`): in the clause a level zips (`zip`), at the second level (`deep`), after the
# zipped prefix of its clause (`unreached`), and in the clause its own list goes to, which no level zips (`own`).
def byname_cells():
    u = 'using s: Sh[T]'
    shapes = {
        'zip': {
            'sel': (f'extension [T]({u})(x: => T) def m(y: T): String = s.s(x) + "|" + s.s(y)\n', '1.m(2)'),
            'direct': (f'extension [T]({u})(x: => T) def m(y: T): String = s.s(x) + "|" + s.s(y)\n', 'm(1)(2)'),
            'ordinary': (f'def f[T]({u})(x: => T)(y: T): String = s.s(x) + "|" + s.s(y)\n', 'f(1)(2)'),
            'between': (f'def g[T](w: Int)({u})(x: => T)(y: T): String = s.s(x) + "|" + s.s(y)\n', 'g(0)(1)(2)'),
        },
        'deep': {
            'sel': (f'extension [T]({u})(x: Int) def m(b: => T)(c: Int): String = "" + x + s.s(b) + c\n', '1.m(2)(3)'),
            'direct': (f'extension [T]({u})(x: Int) def m(b: => T)(c: Int): String = "" + x + s.s(b) + c\n', 'm(1)(2)(3)'),
            'ordinary': (f'def f[T]({u})(a: Int)(b: => T)(c: Int): String = "" + a + s.s(b) + c\n', 'f(1)(2)(3)'),
            'between': (f'def g[T](w: Int)({u})(a: Int)(b: => T)(c: Int): String = "" + a + s.s(b) + c\n', 'g(0)(1)(2)(3)'),
        },
        'unreached': {
            'sel': (f'extension [T]({u})(x: T) def m(y: T, z: => Int = 0): String = s.s(x) + "|" + s.s(y) + z\n', '1.m(2)'),
            'direct': (f'extension [T]({u})(x: T) def m(y: T, z: => Int = 0): String = s.s(x) + "|" + s.s(y) + z\n', 'm(1)(2)'),
            'ordinary': (f'def f[T]({u})(x: T, z: => Int = 0)(y: T): String = s.s(x) + z + "|" + s.s(y)\n', 'f(1)(2)'),
            'between': (f'def g[T](w: Int)({u})(x: T, z: => Int = 0)(y: T): String = s.s(x) + z + "|" + s.s(y)\n', 'g(0)(1)(2)'),
        },
        'own': {
            'sel': (f'extension [T]({u})(x: T) def m(y: => T): String = s.s(x) + "|" + s.s(y)\n', '1.m(2)'),
            'direct': (f'extension [T]({u})(x: T) def m(y: => T): String = s.s(x) + "|" + s.s(y)\n', 'm(1)(2)'),
            'ordinary': (f'def f[T]({u})(x: T)(y: => T): String = s.s(x) + "|" + s.s(y)\n', 'f(1)(2)'),
            'between': (f'def g[T](w: Int)({u})(x: T)(y: => T): String = s.s(x) + "|" + s.s(y)\n', 'g(0)(1)(2)'),
        },
    }
    return [(f'b-{place}-{form}', SH + GIVENS['amb'] + d + f'@main def run(): Unit = println({c})\n')
            for place, forms in shapes.items() for form, (d, c) in forms.items()]


# The review's two programs as written.
REVIEW = {
    'probe-review-default-nested-given': SH + 'given Sh[Int] with { def s(t: Int) = "int" + t }\ngiven Sh[String] with { def s(t: String) = "str" + t }\n'
        'given Int = 2\nobject Fallback { def sh[T]: Sh[T] = new Sh[T] { def s(t: T) = "fallback" } }\n'
        'def f[T](using s: Sh[T] = Fallback.sh[T])(x: Int)(y: Int): String = "done"\n\n'
        '@main def run(): Unit = { println(f(1)(summon[Int])) }\n',
    'probe-review-byname-formal': SH + 'given Sh[Int] with { def s(t: Int) = "int" + t }\ngiven Sh[String] with { def s(t: String) = "str" + t }\n'
        'def f[T](using s: Sh[T])(x: => T)(y: T): String = s.s(y)\n@main def run(): Unit = println(f(1)(2))\n',
}


# An ill-typed body in a list the second try types ahead (an anonymous class, a local class, a lambda), at the first
# level, a deeper one, under the bottom's expected type, and in a using list no level zips: scalac refuses each at the
# body. What the typing ahead made is forgotten with it, so the application tells the body.
ANON_DEFS = ('class Pub(val a: Int = 1)\n' + SH + 'given Sh[Int] with { def s(t: Int) = "int" + t }\n'
             'given Sh[String] with { def s(t: String) = "str" + t }\n')
ANON_BODIES = {'anon': '(new Pub { def y: Int = "s" }).a', 'local': '{ class L { def y: Int = "s"; def a: Int = 2 }; new L().a }',
               'lambda': '((x: Int) => { val y: Int = "s"; x })(2)'}
ANON_PLACES = {
    'direct': ('def f[T](using s: Sh[T])(x: T)(y: T): String = s.s(x) + "|" + s.s(y)\n', 'println(f(1)({b}))'),
    'sel': ('extension [T](using s: Sh[T])(x: T) def m(y: T): String = s.s(x) + "|" + s.s(y)\n', 'println(1.m({b}))'),
    'deep': ('def k[T](using s: Sh[T])(a: Int)(b: T)(c: Int): String = "" + a + s.s(b) + c\n', 'println(k(1)({b})(3))'),
    'bottom': ('def f[T](using s: Sh[T])(x: T)(y: T): String = s.s(x) + "|" + s.s(y)\n', 'val r: String = f(1)({b}); println(r)'),
    'using': ('def g[T](using s: Sh[T])(x: T)(y: T)(using u: Int): String = s.s(x) + "|" + s.s(y) + u\n', 'println(g(1)(2)(using {b}))'),
}
ANON = {f'probe-anon-{place}-{k}': ANON_DEFS + d + '@main def run(): Unit = { ' + body.replace('{b}', b) + ' }\n'
        for place, (d, body) in ANON_PLACES.items() for k, b in ANON_BODIES.items()}


def main():
    out = sys.argv[1]
    os.makedirs(os.path.join(out, 'cells'), exist_ok=True)
    rows = []
    for name, text in cells() + sorted(PROBES.items()) + level_settings() + sorted(EXPECTED.items()) + sorted(DEPENDENT.items()) + search_arg_cells() + byname_cells() + sorted(REVIEW.items()) + sorted(ANON.items()):
        d = os.path.join(out, 'cells', name)
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, 'Test.scala'), 'w').write(text)
        rows.append(name)
    assert len(rows) == len(set(rows)), 'a cell named twice'
    open(os.path.join(out, 'cells.tsv'), 'w').write(''.join(f'{r}\t\n' for r in rows))
    print(f'using-second-try gen: {len(rows)} cells')


if __name__ == '__main__':
    main()
