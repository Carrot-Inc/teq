#!/usr/bin/env python3
"""tests/inline-bindings/judge.py --self-test
   tests/inline-bindings/judge.py <table> [--oracle <tsv>] [--pins <tsv>] [--binaries <a,b>] [--suffix -<x>]
                                          [--cells <a,b>]
   tests/inline-bindings/judge.py <table> --write-oracle <tsv>
judges teq's records of a table gen.py wrote (<table> is its directory, e.g. <dir>/where) against scalac 3.8.4's.

First a self-test of planted records (good and bad) through the same loader and judging functions; the judge stops
(exit 2) if any planted record is judged wrongly. Then it judges <table>/records/ against <table>/manifest.json and
writes into <table>: table.tsv and table.md (a row per leg), and for each binary judged record-<who>.txt and
results-<who>.txt. --cells judges those cells alone, into <table>/tmp/.

The records: <table>/records/<who>/<cell>.json, teq's legs of a cell, and records/scalac/<oracle>/<cell>.json,
scalac's compile and run of a cell for one oracle; each a JSON object that names its cell (and its who or its
oracle) and ends with "end": "END". A teq record holds `legs`, each its build, its target and its steps (name, kind,
cmd, rc, stdout, stderr, timeout, stdout_truncated, stderr_truncated); a scalac record its compile (status, errors)
and its run. A record that holds a machine's path (a home directory with its login, /tmp/, /var/folders/) is not
judged: a record says what ran, never where.

The oracle as a tsv: --oracle reads scalac's answers from it instead of records/scalac/, a line per cell and oracle,
the columns ORACLE_COLS: the cell, the oracle, the kind (`answer`, or `refuses` where scalac refuses the cell), the
outcome (the run's class, or scalac's first error), the output (the run's stdout lines byte for byte, a JSON list), the
stderr (the program's standard error lines, a JSON list, the runtime's own lines and a throw's report set apart: the
outcome holds the throw). --write-oracle
writes it from records/scalac/; an oracle answer not judged is not written. A missing file is a problem, and so is a
line twice, a line of a cell or an oracle the manifest does not name, a cut line and a line holding a machine's path.

Pins (--pins): a tsv, a pinned cell a line: the dotty function, its place in dotty 3.8.4, the table, the cell; more
columns are notes. A pin of this table whose cell is not in the manifest, or has a leg not judged, is a problem, and
so is a pin of a table none of TABLES names.

Verdicts: AS SCALAC, DIFFERS, REFUSED (teq refuses where scalac compiles), scalac REFUSES, NOT JUDGED.
Answer compared: the run's stdout lines exactly, plus an outcome class: ok, threw NPE (a JVM
NullPointerException, a node TypeError reading a property of null, Scala.js's wrapped forms), threw <class>,
exit <rc>.  Stack-trace text is never compared.
Oracle per leg: whole -> scalac whole, products/scalacjar/teqjar -> scalac with the library apart;
jvm and interp legs against scalac JVM, js legs against scalac + Scala.js.

A binary's record, record-<who>.txt: a cell a line, the cells with a leg that is not AS SCALAC alone, sorted; after a
tab the verdicts of its legs in the order its first line names (the manifest's builds by its targets), a word each
(TOKENS). results-<who>.txt is the same for tests/support/pending.py: `pass <cell>`, `fail <cell>` and the verdicts
after a tab, or `skip <cell>` and after a tab its first leg not judged.

--hold <suite>: <table>/results-<who>.txt (who: --binaries, default teq) held to tests/pending/<suite>.txt leg by leg,
since pending.py compares a list's names alone (its other suites' notes are the first line of a difference, never
compared). A listed cell that failed is to have its listed verdict on every leg: any leg that differs is a problem,
named, a leg away from as-scalac said so; a listed line that is not a verdict a leg is one too, and so is a listed
cell the run lacks, and a cell of the run with a leg not judged, listed or not (a leg as scalac that stops being
judged moves away from it too; its line is kept). A cell that passes now, or one unlisted that fails, is
pending.py's (--update takes the first out, --add writes the second in). With --update, the lines of the listed cells whose legs differ
only where they are now as scalac are written again (through pending.py's own read and write); a leg away from
as-scalac or from one failing verdict to another is never written by a flag. Exit 1 with a problem.

Exit status: 0 when the records are judged without a problem, 1 with one, 2 when the self-test fails or the command
is wrong.
"""
import copy
import hashlib
import io
import json
import pathlib
import re
import sys
import tempfile

PANIC_RE = re.compile(r"panicked at|internal error|internal compiler error|RUST_BACKTRACE|stack backtrace|"
                      r"unreachable code|not yet implemented", re.I)
DIAG_RE = re.compile(r"^\S[^\n]*:\d+:\d+: error\b|^\s*\d+ errors? found|^error\b|^Error: ", re.M)
NPE_RE = re.compile(r"NullPointerException|Cannot read propert(?:y|ies) of null|Cannot set propert(?:y|ies) of null|"
                    r"null is not an object")
EXC_RE = re.compile(r'(?:Exception in thread "main" |THREW )([\w.$]+)')
JSERR_RE = re.compile(r'^(\w*Error): ', re.M)
# What a runtime writes on standard error of its own, never the program's: the JVM's VM warnings and its pick-up of an
# environment's options, node's process warnings. Each such line is set apart before a program's stderr is compared.
NOISE_RE = re.compile(r'^(?:OpenJDK 64-Bit Server VM warning: |Java HotSpot\(TM\) 64-Bit Server VM warning: |Picked up '
                      r'(?:JAVA_TOOL_OPTIONS|_JAVA_OPTIONS|JDK_JAVA_OPTIONS): |\(node:\d+\) |\(Use `node --trace-)')
# node's report of an uncaught throw begins with the program file's line (`<file>.js:<line>`), then the source line.
NODE_REPORT_RE = re.compile(r'^\S+\.m?js:\d+$')
# A machine's path: a home directory with its login, a temporary directory.
MACHINE_RE = re.compile(r'/home/[A-Za-z_][A-Za-z0-9._-]*/|/Users/[A-Za-z_][A-Za-z0-9._-]*/|/tmp/|/var/folders/')


def oracle_for(build, target, manifest=None):
    """The oracle a leg is judged by: whole -> whole and any other build -> apart; js against Scala.js, jvm and interp
    the JVM."""
    side = 'sjs' if target == 'js' else 'jvm'
    return side + ('-whole' if build == 'whole' else '-apart')


# ---------------------------------------------------------------- loading

def read_json(path):
    """-> (obj, None) or (None, reason)."""
    try:
        text = path.read_text()
    except OSError as e:
        return None, 'unreadable record (%s)' % e
    if not text.strip():
        return None, 'empty record'
    try:
        obj = json.loads(text)
    except ValueError:
        return None, 'cut record (not whole JSON)'
    if not isinstance(obj, dict) or obj.get('end') != 'END':
        return None, 'cut record (no end mark)'
    m = MACHINE_RE.search(text)
    if m:
        return None, 'record holds a machine path (%s)' % m.group(0)
    return obj, None


def load(root, manifest, scalac_records=True):
    """-> (teq, scalac, problems): teq[(who, cell, build, target)] = leg or ('BAD', reason);
    scalac[(cell, oracle)] = record or ('BAD', reason), from records/scalac/ unless scalac_records is false."""
    cells = {c['id'] for c in manifest['cells']}
    builds, targets = set(manifest['builds']), set(manifest['targets'])
    teq, scalac, problems = {}, {}, []
    rec = root / 'records'
    seen_binary = {}
    for who in manifest['binaries']:
        d = rec / who
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if p.name.endswith('.part'):
                problems.append('unfinished write: %s/%s' % (who, p.name))
                continue
            if not p.name.endswith('.json'):
                problems.append('stray file: %s/%s' % (who, p.name))
                continue
            stem = p.name[:-5]
            if stem not in cells:
                problems.append('stray record: %s/%s (cell not in the manifest)' % (who, p.name))
                continue
            seen_binary.setdefault(who, {}).setdefault(stem, None)
            obj, bad = read_json(p)
            if obj is None:
                problems.append('%s: %s/%s' % (bad, who, stem))
                for b in builds:
                    for t in targets:
                        teq[(who, stem, b, t)] = ('BAD', bad)
                continue
            if obj.get('cell') != stem or obj.get('who') != who:
                problems.append('stray record: %s/%s names cell %r who %r' % (who, stem, obj.get('cell'), obj.get('who')))
                for b in builds:
                    for t in targets:
                        teq[(who, stem, b, t)] = ('BAD', 'record names another cell')
                continue
            seen_binary[who][stem] = ('BOUND', obj.get('binary'))
            if obj.get('sources') is None or obj.get('sources') != sources_digest(root / 'src' / stem):
                problems.append('a record of other sources: %s/%s (made from sources that are not src/%s now)'
                                % (who, stem, stem))
                for b in builds:
                    for t in targets:
                        teq[(who, stem, b, t)] = ('BAD', 'a record of other sources')
                continue
            for leg in obj.get('legs', []):
                b, t = leg.get('build'), leg.get('target')
                if b not in builds or t not in targets:
                    problems.append('stray leg: %s/%s build %r target %r' % (who, stem, b, t))
                    continue
                key = (who, stem, b, t)
                if key in teq:
                    problems.append('duplicated record: %s/%s %s %s' % (who, stem, b, t))
                    teq[key] = ('BAD', 'duplicated record')
                else:
                    teq[key] = leg
    for who, by_cell in seen_binary.items():
        problems += provenance_problems(rec, who, by_cell)
    for oracle in manifest['oracles'] if scalac_records else []:
        d = rec / 'scalac' / oracle
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if p.name.endswith('.part'):
                problems.append('unfinished write: scalac/%s/%s' % (oracle, p.name))
                continue
            stem = p.name[:-5] if p.name.endswith('.json') else p.name
            if stem not in cells:
                problems.append('stray record: scalac/%s/%s (cell not in the manifest)' % (oracle, p.name))
                continue
            obj, bad = read_json(p)
            if obj is None:
                problems.append('%s: scalac/%s/%s' % (bad, oracle, stem))
                scalac[(stem, oracle)] = ('BAD', bad)
                continue
            if obj.get('cell') != stem or obj.get('oracle') != oracle:
                problems.append('stray record: scalac/%s/%s names cell %r oracle %r' % (oracle, stem, obj.get('cell'),
                                                                                       obj.get('oracle')))
                scalac[(stem, oracle)] = ('BAD', 'record names another cell')
                continue
            scalac[(stem, oracle)] = obj
    return teq, scalac, problems


def sources_digest(d):
    """The digest of a cell's sources as run.py compiled them: every file under `d` by its path there and its bytes,
    sorted; None where `d` is no directory."""
    d = pathlib.Path(d)
    if not d.is_dir():
        return None
    h = hashlib.sha256()
    for f in sorted(p for p in d.rglob('*') if p.is_file()):
        h.update(f.relative_to(d).as_posix().encode('utf-8') + b'\0' + f.read_bytes() + b'\0')
    return h.hexdigest()


def provenance_problems(rec, who, by_cell):
    """The run's header, records/binary-<who>.json (run.py), required and whole, and bound to the records it made:
    one binary from the run's start to its finish (its digest), no cell the runner left not whole, a count of cells that
    is the records' and above zero, and each record naming that binary's digest. The header holds the fields read here
    and no other: a field nothing checks does not stand in it."""
    head, bad = read_json(rec / ('binary-%s.json' % who))
    if head is None:
        return ['the run\'s header binary-%s.json: %s' % (who, bad)]
    out = []
    if not isinstance(head, dict) or set(head) != HEADER_KEYS or any(
            not isinstance(head.get(s), dict) or set(head[s]) != SIDE_KEYS for s in ('start', 'finish')):
        return ['the run\'s header binary-%s.json is not of the fields %s, each side %s: %s'
                % (who, sorted(HEADER_KEYS), sorted(SIDE_KEYS), json.dumps(head, sort_keys=True)[:300])]
    start, finish = head.get('start') or {}, head.get('finish') or {}
    digest = start.get('sha256')
    if not digest or not finish.get('sha256'):
        out.append('the run\'s header binary-%s.json names no binary digest at its start or finish' % who)
    elif digest != finish.get('sha256') or head.get('changed') is not False:
        out.append('the run\'s header binary-%s.json: the binary changed during the run' % who)
    if head.get('not_whole') != []:
        out.append('the run\'s header binary-%s.json: cells the runner left not whole: %s'
                   % (who, head.get('not_whole')))
    if not isinstance(head.get('cells'), int) or head.get('cells') <= 0:
        out.append('the run\'s header binary-%s.json counts no cell' % who)
    elif head.get('cells') != len(by_cell):
        out.append('the run\'s header binary-%s.json counts %s cells, the records are %d'
                   % (who, head.get('cells'), len(by_cell)))
    unbound = sorted(c for c, b in by_cell.items() if b is not None and b[1] != digest)
    if digest and unbound:
        out.append('records not of the run\'s binary (binary-%s.json): %s%s'
                   % (who, ', '.join(unbound[:5]), ' and %d more' % (len(unbound) - 5) if len(unbound) > 5 else ''))
    return out


# ---------------------------------------------------------------- judging

def nj(reason):
    return ('NOT JUDGED', reason)


def first_line(text, pat=None):
    for ln in text.splitlines():
        if ln.strip() and (pat is None or re.search(pat, ln)):
            return ln.strip()[:240]
    return ''


def throw_class(text):
    if NPE_RE.search(text):
        return 'threw NPE'
    m = EXC_RE.search(text)
    if m:
        return 'threw ' + m.group(1)
    m = JSERR_RE.search(text)
    if m:
        return 'threw ' + m.group(1)
    return None


def stdout_lines(out):
    """The run's standard output as its lines, byte for byte: trailing spaces and a carriage return kept; a missing
    final newline is a line of its own (`<no newline at end>`), so that two outputs are equal only where their bytes
    are."""
    lines = out.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    elif out:
        lines.append('<no newline at end>')
    return lines


def stderr_lines(err, threw):
    """The program's standard error, compared as its output is: the runtime's own lines (NOISE_RE) set apart, and,
    where the run threw (its outcome), the throw's report from its first line on, which the outcome holds."""
    out = []
    for ln in err.split('\n'):
        if threw and (EXC_RE.search(ln) or JSERR_RE.match(ln) or NPE_RE.search(ln) or NODE_REPORT_RE.match(ln)):
            break
        if ln == '' or NOISE_RE.match(ln):
            continue
        out.append(ln)
    return out


def classify_run(st):
    """A run step (jvm, node, interp, driver) -> ('ANSWER', lines, outcome, stderr lines) | REFUSED | NOT JUDGED."""
    if st is None:
        return nj('run missing')
    if st.get('timeout') or st.get('driver_timeout'):
        return nj('run past its bound (rc %s)' % st.get('rc'))
    if st.get('stdout_truncated') or st.get('stderr_truncated'):
        return nj('captured output truncated')
    kind = st.get('kind')
    out, err, rc = st.get('stdout', ''), st.get('stderr', ''), st.get('rc')
    lines = stdout_lines(out)
    if kind == 'driver':
        if st.get('segment') != 'complete':
            return nj('Scala.js driver segment %s (driver rc %s)' % (st.get('segment'), st.get('driver_rc')))
        if lines and lines[-1].startswith('THREW '):
            return ('ANSWER', lines[:-1], throw_class(lines[-1]) or 'threw (unrecognized)', stderr_lines(err, True))
        return ('ANSWER', lines, 'ok', stderr_lines(err, False))
    if kind not in ('jvm', 'node', 'interp'):
        return nj('run of unknown kind %r' % kind)
    if not isinstance(rc, int):
        return nj('run without an exit code')
    if kind == 'interp':
        if PANIC_RE.search(err) or rc in (101, 134, 139):
            return nj('teq interp internal error or panic: ' + first_line(err))
        if rc == 3:
            return nj('teq interp does not execute this (exit 3): ' + first_line(err))
        if rc != 0 and DIAG_RE.search(err) and not throw_class(err):
            return ('REFUSED', first_line(err, r'error') or first_line(err), err.strip('\n'))
    if rc == 0:
        return ('ANSWER', lines, 'ok', stderr_lines(err, False))
    threw = throw_class(err + '\n' + out)
    return ('ANSWER', lines, threw or 'exit %d' % rc, stderr_lines(err, bool(threw)))


def classify_build_failure(st):
    err = st.get('stderr', '') + '\n' + st.get('stdout', '')
    if st.get('timeout'):
        return nj('%s past its bound' % st.get('name'))
    if st.get('name') == 'scalac-jar':
        return nj('scalac jar missing')
    if PANIC_RE.search(err) or st.get('rc') in (101, 134, 139):
        return nj('teq internal error or panic in %s: %s' % (st.get('name'), first_line(err, r'panick|internal|error')
                                                            or first_line(err)))
    if DIAG_RE.search(err):
        return ('REFUSED', '%s: %s' % (st.get('name'), first_line(err, r'error') or first_line(err)),
                '%s\n%s' % (st.get('name'), err.strip('\n')))
    return nj('%s failed unclassified (rc %s): %s' % (st.get('name'), st.get('rc'), first_line(err)))


def teq_answer(leg):
    if leg is None:
        return nj('record missing')
    if isinstance(leg, tuple):
        return nj(leg[1])
    steps = leg.get('steps') or []
    if not steps:
        return nj('leg without steps')
    for st in steps:
        if st.get('stdout_truncated') or st.get('stderr_truncated'):
            return nj('captured output truncated in ' + str(st.get('name')))
        if st.get('name') in ('run', 'interp'):
            continue
        if st.get('timeout') or st.get('rc') != 0:
            return classify_build_failure(st)
    last = steps[-1]
    if last.get('name') not in ('run', 'interp'):
        return nj('no run step after a passing build')
    return classify_run(last)


def scalac_answer(rec):
    if rec is None:
        return nj('scalac record missing')
    if isinstance(rec, tuple):
        if rec[0] == 'ORACLE':   # an answer of the oracle's tsv
            return rec[1]
        return nj('scalac ' + rec[1])
    comp = rec.get('compile') or {}
    s = comp.get('status')
    if s == 'refused':
        return ('SCALAC REFUSES', first_line(comp.get('errors', ''), r'rror') or first_line(comp.get('errors', '')))
    if s == 'timeout':
        return nj('scalac compile past its bound')
    if s != 'ok':
        return nj('scalac compile %s: %s' % (s, first_line(comp.get('errors', ''))))
    a = classify_run(rec.get('run'))
    if a[0] == 'NOT JUDGED':
        return nj('scalac ' + a[1])
    return a


def verdict(t, s):
    if s[0] == 'NOT JUDGED':
        return 'NOT JUDGED', s[1]
    if t[0] == 'NOT JUDGED':
        return 'NOT JUDGED', t[1]
    if s[0] == 'SCALAC REFUSES':
        return 'scalac REFUSES', s[1]
    if s[0] != 'ANSWER':
        return 'NOT JUDGED', 'scalac answer of kind ' + s[0]
    if t[0] == 'REFUSED':
        return 'REFUSED', t[1]
    if t[0] != 'ANSWER':
        return 'NOT JUDGED', 'teq answer of kind ' + t[0]
    if t[1] == s[1] and t[2] == s[2] and t[3] == s[3]:
        return 'AS SCALAC', ''
    return 'DIFFERS', ''


def observation_digest(a):
    """The leg's whole normalised observation as a digest: for an answer its output byte for byte, its outcome and its
    stderr; for a refusal its whole diagnostics; for scalac's side the oracle's answer. A listed leg is held to it."""
    return hashlib.sha256(json.dumps(list(a), ensure_ascii=False).encode('utf-8')).hexdigest()[:12]


def render(a):
    if a[0] == 'ANSWER':
        return ' / '.join(a[1]) + ' => ' + a[2] + (' [stderr: %s]' % ' / '.join(a[3]) if a[3] else '')
    return a[0] + ': ' + a[1]


def judge(root, manifest, oracle=None):
    """oracle: the oracle's tsv to read scalac's answers from, else records/scalac/."""
    teq, scalac, problems = load(root, manifest, scalac_records=oracle is None)
    if oracle is not None:
        scalac, more = read_oracle_tsv(oracle, manifest)
        problems += more
    rows = []
    for c in manifest['cells']:
        cid = c['id']
        for o in manifest['oracles']:
            if (cid, o) not in scalac:
                problems.append('missing scalac record: %s %s' % (cid, o))
        for who in manifest['binaries']:
            for b in manifest['builds']:
                for t in manifest['targets']:
                    if (who, cid, b, t) not in teq:
                        problems.append('missing record: %s %s %s %s' % (who, cid, b, t))
        oracle_answers = {o: scalac_answer(scalac.get((cid, o))) for o in manifest['oracles']}
        distinct = {render(a) for a in oracle_answers.values()}
        agree = 'agree' if len(distinct) == 1 else '; '.join('%s: %s' % (o, render(a))
                                                              for o, a in oracle_answers.items())
        for b in manifest['builds']:
            for t in manifest['targets']:
                o = oracle_for(b, t, manifest)
                s = oracle_answers[o]
                row = {'cell': cid, 'recv': c['recv'], 'obj': c['obj'], 'body': c['body'], 'build': b, 'target': t,
                       'oracle': o, 'scalac': render(s), 'scalac_oracles': agree}
                row['scalac_obs'] = observation_digest(s)
                for who in manifest['binaries']:
                    ta = teq_answer(teq.get((who, cid, b, t)))
                    v, why = verdict(ta, s)
                    row[who + '_verdict'] = v
                    row[who] = render(ta)
                    row[who + '_why'] = why
                    row[who + '_obs'] = observation_digest(ta)
                rows.append(row)
    return rows, problems


# ---------------------------------------------------------------- the oracle's tsv, pins, a binary's record

ORACLE_COLS = ['cell', 'oracle', 'kind', 'outcome', 'output', 'stderr']


def oracle_tsv(manifest, scalac):
    """The oracle's tsv from scalac's records (load's scalac): -> (text, problems)."""
    lines = [oracle_header(manifest)]
    problems = []
    for c in manifest['cells']:
        for o in manifest['oracles']:
            a = scalac_answer(scalac.get((c['id'], o)))
            if a[0] == 'ANSWER':
                row = [c['id'], o, 'answer', a[2], json.dumps(a[1]), json.dumps(a[3])]
            elif a[0] == 'SCALAC REFUSES':
                row = [c['id'], o, 'refuses', a[1], '[]', '[]']
            else:
                problems.append('oracle not written: %s %s: %s' % (c['id'], o, a[1]))
                continue
            lines.append('\t'.join(tsv_cell(v) for v in row))
    return '\n'.join(lines) + '\n', problems


SCALAC_RELEASE = '3.8.4'


def oracle_header(manifest):
    """The oracle's first line: scalac's release, the table and the columns, each checked when it is read."""
    return '# scalac %s, the %s table: %s' % (SCALAC_RELEASE, manifest.get('table', '-'), ', '.join(ORACLE_COLS))


def read_oracle_tsv(path, manifest):
    """The oracle's tsv: -> (scalac, problems), scalac[(cell, oracle)] = ('ORACLE', answer) or ('BAD', reason)."""
    cells, oracles = {c['id'] for c in manifest['cells']}, set(manifest['oracles'])
    scalac, problems = {}, []
    try:
        text = pathlib.Path(path).read_text(encoding='utf-8')
    except OSError:
        return scalac, ['oracle tsv missing: %s' % pathlib.Path(path).name]
    want = oracle_header(manifest)
    first = text.split('\n', 1)[0]
    if first != want:
        problems.append('oracle header is not %r: %r (its release, table and columns are checked)' % (want, first))
    for n, line in enumerate(text.split('\n'), 1):
        if not line.strip() or line.startswith('#'):
            continue
        f = line.split('\t')
        if len(f) < 2 or f[0] not in cells:
            problems.append('stray oracle line %d: %s (cell not in the manifest)' % (n, ' '.join(f[:2])))
            continue
        if f[1] not in oracles:
            problems.append('stray oracle line %d: %s %s (oracle not in the manifest)' % (n, f[0], f[1]))
            continue
        key = (f[0], f[1])
        if key in scalac:
            problems.append('duplicated oracle line %d: %s %s' % (n, f[0], f[1]))
            scalac[key] = ('BAD', 'duplicated oracle line')
            continue
        bad, out = None, None
        m = MACHINE_RE.search(line)
        if m:
            bad = 'oracle line holds a machine path (%s)' % m.group(0)
        elif len(f) != len(ORACLE_COLS) or f[2] not in ('answer', 'refuses'):
            bad = 'cut oracle line'
        else:
            err = None
            try:
                out, err = json.loads(f[4]), json.loads(f[5])
            except ValueError:
                pass
            if not isinstance(out, list) or not all(isinstance(x, str) for x in out) or \
                    not isinstance(err, list) or not all(isinstance(x, str) for x in err):
                bad = 'cut oracle line'
        if bad:
            problems.append('%s: line %d, %s %s' % (bad, n, f[0], f[1]))
            scalac[key] = ('BAD', bad)
            continue
        scalac[key] = ('ORACLE', ('ANSWER', out, f[3], err) if f[2] == 'answer' else ('SCALAC REFUSES', f[3]))
    return scalac, problems


# The tables gen.py writes, and the one of programs/.
TABLES = ('where', 'receiver', 'programs')


def check_pins(path, manifest, rows):
    """The pins' tsv against this table's cells and their verdicts: -> problems."""
    try:
        text = pathlib.Path(path).read_text(encoding='utf-8')
    except OSError:
        return ['pins tsv missing: %s' % pathlib.Path(path).name]
    table = manifest.get('table')
    cells = {c['id'] for c in manifest['cells']}
    unjudged = {r['cell'] for r in rows for who in manifest['binaries'] if r[who + '_verdict'] == 'NOT JUDGED'}
    problems = []
    for n, line in enumerate(text.split('\n'), 1):
        if not line.strip() or line.startswith('#'):
            continue
        f = line.split('\t')
        if len(f) < 4:
            problems.append('cut pin line %d' % n)
            continue
        pin, _place, t, cell = f[:4]
        if t not in TABLES and t != table:
            problems.append('pin of an unknown table, line %d: %s: %s %s' % (n, pin, t, cell))
        elif t != table:
            continue
        elif cell not in cells:
            problems.append('pin names an absent cell, line %d: %s: %s' % (n, pin, cell))
        elif cell in unjudged:
            problems.append('pin names a cell not judged, line %d: %s: %s' % (n, pin, cell))
    return problems


TOKENS = {'AS SCALAC': 'as-scalac', 'DIFFERS': 'differs', 'REFUSED': 'refused', 'scalac REFUSES': 'scalac-refuses',
          'NOT JUDGED': 'not-judged'}


def leg_names(manifest):
    return ['%s:%s' % (b, t) for b in manifest['builds'] for t in manifest['targets']]


def cell_verdicts(rows, manifest, who):
    """-> [(cell, its legs' verdicts in leg_names' order)], in the manifest's order of the cells."""
    by = {}
    for r in rows:
        by.setdefault(r['cell'], {})[(r['build'], r['target'])] = r[who + '_verdict']
    return [(c['id'], [by[c['id']][(b, t)] for b in manifest['builds'] for t in manifest['targets']])
            for c in manifest['cells']]


def leg_token(row, who):
    """A leg's word in a list line: `as-scalac`, or a failing verdict bound to the leg's whole observation and the
    oracle's answer, `<verdict>:<teq's digest>:<the oracle's digest>`: another wrong answer is another token."""
    v = row[who + '_verdict']
    if v in ('AS SCALAC', 'NOT JUDGED'):
        return TOKENS[v]
    return '%s:%s:%s' % (TOKENS[v], row.get(who + '_obs', '-'), row.get('scalac_obs', '-'))


TOKEN_RE = re.compile(r'^(?:as-scalac|not-judged|(?:differs|refused|scalac-refuses):[0-9a-f]{12}:[0-9a-f]{12})$')


def words_of(note):
    """A list line's legs as their verdict words, the digests left out (for display and the self-test's shapes)."""
    return [w.split(':')[0] for w in note.split(' ')]


def cell_tokens(rows, manifest, who):
    """-> [(cell, its legs' tokens in leg_names' order)], in the manifest's order of the cells."""
    by = {}
    for r in rows:
        by.setdefault(r['cell'], {})[(r['build'], r['target'])] = leg_token(r, who)
    return [(c['id'], [by[c['id']][(b, t)] for b in manifest['builds'] for t in manifest['targets']])
            for c in manifest['cells']]


def record_text(rows, manifest, who):
    lines = ['# %s, %s: a cell a line where a leg is not as scalac; its legs: %s' % (
        manifest.get('table', '-'), who, ' '.join(leg_names(manifest)))]
    toks = dict(cell_tokens(rows, manifest, who))
    for cid, vs in sorted(cell_verdicts(rows, manifest, who)):
        if any(v != 'AS SCALAC' for v in vs):
            lines.append(cid + '\t' + ' '.join(toks[cid]))
    return '\n'.join(lines) + '\n'


def results_text(rows, manifest, who):
    lines = []
    names = leg_names(manifest)
    toks = dict(cell_tokens(rows, manifest, who))
    for cid, vs in cell_verdicts(rows, manifest, who):
        if 'NOT JUDGED' in vs:
            lines.append('skip %s\tnot judged: %s' % (cid, names[vs.index('NOT JUDGED')]))
        elif all(v == 'AS SCALAC' for v in vs):
            lines.append('pass ' + cid)
        else:
            lines.append('fail %s\t%s' % (cid, ' '.join(toks[cid])))
    return '\n'.join(lines) + '\n'


def hold(listed, results, names):
    """A run's results (results_text's lines) held to its list's lines (cell -> its verdicts, a word a leg in the order
    names gives), leg by leg -> (problems, improved): a listed cell that failed is to have on every leg the verdict its
    line has; a cell of the run with a leg not judged (`skip`: past its bound, a panic, a jar missing), listed or not,
    is a problem, since a leg as scalac that stops being judged moves away from it too, and its line is kept; a cell
    that passes, or one unlisted that fails, is tests/support/pending.py's (--update takes the first out, --add writes
    the second in). improved: {cell: the run's line} of the listed cells whose legs differ only where they are now as
    scalac, the lines --update writes."""
    run = {}
    for line in results.splitlines():
        head, _, note = line.partition('\t')
        verdict, _, cell = head.partition(' ')
        if cell:
            run[cell] = (verdict, note)
    words = set(TOKENS.values())
    problems, improved = [], {}
    for cell, (verdict, note) in sorted(run.items()):
        if verdict == 'skip':
            problems.append('%s: %s on this run (%s)' % (cell, note or 'a leg not judged',
                                                         'listed: %s' % listed[cell] if cell in listed else 'unlisted'))
    for cell, note in sorted(listed.items()):
        if cell not in run:
            problems.append('%s: listed, and no cell of the run' % cell)
            continue
        verdict, now = run[cell]
        if verdict != 'fail':
            continue
        was, got = note.split(' '), now.split(' ')
        if len(was) != len(names) or not {w.split(':')[0] for w in was} <= words or \
                any(w.split(':')[0] not in ('as-scalac', 'not-judged') and len(w.split(':')) != 3 for w in was):
            problems.append('%s: its listed line is not %d legs in the order %s, each `as-scalac` or a verdict with '
                            'its observation\'s and the oracle\'s digests: %r' % (cell, len(names), ' '.join(names), note))
            continue
        if got == was:
            continue
        changes = ['%s %s -> %s%s' % (names[i], was[i], got[i], ' (away from as-scalac)' if was[i] == 'as-scalac' else
                                       ' (another observation)' if was[i].split(':')[0] == got[i].split(':')[0] else '')
                   for i in range(len(names)) if was[i] != got[i]]
        problems.append('%s: its legs differ from its listed line: %s' % (cell, '; '.join(changes)))
        if all(got[i] == 'as-scalac' for i in range(len(names)) if was[i] != got[i]):
            improved[cell] = now
    return problems, improved


def regressions(board_text, results_text):
    """The cells that fail in `results_text` (a run's results-<who>.txt) and that the board's list `board_text`
    (tests/board/suites/<suite>.tsv) holds as passing: a regression, which --add never writes into the list."""
    passing = set()
    for ln in board_text.splitlines():
        cols = ln.split('\t')
        if len(cols) >= 2 and not ln.startswith('#') and cols[1] == 'pass':
            passing.add(cols[0])
    out = []
    for ln in results_text.splitlines():
        if ln.startswith('fail '):
            cell = ln[len('fail '):].split('\t', 1)[0]
            if cell in passing:
                out.append(cell)
    return sorted(out)


def zero_cells(rows):
    """A judged run of no cell is no evidence that anything ran: a failure, named."""
    return [] if rows else ['no cell was judged: a run of zero cells']


def pending_module():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'support'))
    import pending
    return pending


def hold_list(suite, results, names, update=False, out=None):
    """hold over tests/pending/<suite>.txt, read and written by tests/support/pending.py's own read and write; with
    update the improved lines are written and no longer problems -> problems."""
    pending = pending_module()
    listed = pending.read(suite)
    problems, improved = hold(listed, results, names)
    if update and improved:
        for cell, now in improved.items():
            listed[cell] = now
        pending.write(suite, listed)
        problems = [p for p in problems if p.split(':')[0] not in improved]
        print('%s: %d listed lines written again, their changed legs now as scalac: %s' % (
            suite, len(improved), ' '.join(sorted(improved)[:20])), file=out or sys.stdout)
    return problems


# ---------------------------------------------------------------- self-test

GOOD = 'start\ninit H\ninit O\n42\nend\n'


def run_step(kind, stdout=GOOD, rc=0, stderr='', timeout=False):
    return {'name': 'interp' if kind == 'interp' else 'run', 'kind': kind, 'cmd': ['x'], 'rc': rc, 'stdout': stdout,
            'stderr': stderr, 'timeout': timeout, 'stdout_truncated': False, 'stderr_truncated': False}


def ok_step(name):
    return {'name': name, 'cmd': ['x'], 'rc': 0, 'stdout': '', 'stderr': '', 'timeout': False,
            'stdout_truncated': False, 'stderr_truncated': False}


def good_leg(b, t):
    steps = [] if b == 'whole' else [ok_step('lib-jvm-products' if t == 'jvm' else 'lib-check-products')]
    if t == 'interp':
        steps.append(run_step('interp'))
    else:
        steps += [ok_step('build'), run_step('jvm' if t == 'jvm' else 'node')]
    return {'build': b, 'target': t, 'steps': steps}


def good_teq(who, cid, man):
    return {'who': who, 'cell': cid, 'legs': [good_leg(b, t) for t in man['targets'] for b in man['builds']],
            'end': 'END'}


def good_scalac(cid, oracle):
    if oracle.startswith('sjs'):
        run = {'kind': 'driver', 'stdout': GOOD, 'rc': 0, 'timeout': False, 'segment': 'complete', 'driver_rc': 0,
               'driver_timeout': False, 'stdout_truncated': False, 'stderr_truncated': False, 'stderr': ''}
    else:
        run = run_step('jvm')
    return {'who': 'scalac', 'cell': cid, 'oracle': oracle, 'compile': {'status': 'ok', 'errors': ''}, 'run': run,
            'end': 'END'}


def leg_of(rec, b, t):
    for leg in rec['legs']:
        if leg['build'] == b and leg['target'] == t:
            return leg
    raise KeyError((b, t))


NPE_JVM = 'Exception in thread "main" java.lang.NullPointerException: Cannot invoke "p.O$.n()" because ... is null\n'
NPE_NODE = "/x/out.js:9\n    H$().key.n\n TypeError: Cannot read properties of null (reading 'n')\n    at Main\n"


def planted_cases():
    """(name, mutate(teq_recs, scalac_recs, files), expected {(build, target): verdict} overrides, problem substrings,
    default verdict for the other legs)."""
    cases = []

    def case(name, mutate, expect=None, problems=(), default='AS SCALAC'):
        cases.append((name, mutate, expect or {}, list(problems), default))

    def m_run(b, t, **kw):
        def f(T, S, F, cid):
            leg = leg_of(T[cid], b, t)
            leg['steps'][-1].update(kw)
        return f

    case('good', lambda T, S, F, cid: None)
    case('source-changed', lambda T, S, F, cid: F.update({('src', cid): 'package %s\n@main def run(): Unit = println(999)\n'
                                                            % cid}), default='NOT JUDGED', problems=['a record of other sources'])
    case('record-without-sources', lambda T, S, F, cid: F.update({('no-sources', cid): ''}), default='NOT JUDGED',
         problems=['a record of other sources'])
    case('teq-missing-file', lambda T, S, F, cid: T.pop(cid), default='NOT JUDGED', problems=['missing record'])
    case('teq-missing-leg', lambda T, S, F, cid: T[cid]['legs'].remove(leg_of(T[cid], 'products', 'js')),
         {('products', 'js'): 'NOT JUDGED'}, ['missing record'])
    case('scalac-missing', lambda T, S, F, cid: S.pop((cid, 'jvm-whole')),
         {('whole', 'jvm'): 'NOT JUDGED', ('whole', 'interp'): 'NOT JUDGED'}, ['missing scalac record'])
    case('teq-empty-file', lambda T, S, F, cid: F.update({('teq', cid): ''}), default='NOT JUDGED',
         problems=['empty record'])
    case('scalac-empty-file', lambda T, S, F, cid: F.update({('scalac', cid, 'sjs-apart'): ''}),
         {('products', 'js'): 'NOT JUDGED'}, ['empty record'])
    case('teq-cut-file', lambda T, S, F, cid: F.update({('teq', cid): json.dumps(T[cid])[:300]}),
         default='NOT JUDGED', problems=['cut record'])
    case('teq-no-end', lambda T, S, F, cid: T[cid].pop('end'), default='NOT JUDGED', problems=['cut record'])
    case('scalac-cut-file', lambda T, S, F, cid: F.update({('scalac', cid, 'jvm-apart'):
                                                          json.dumps(S[(cid, 'jvm-apart')])[:120]}),
         {('products', 'jvm'): 'NOT JUDGED', ('products', 'interp'): 'NOT JUDGED'}, ['cut record'])
    case('teq-empty-output', m_run('whole', 'jvm', stdout=''), {('whole', 'jvm'): 'DIFFERS'})
    case('teq-cut-output', m_run('whole', 'js', stdout='start\ninit H\ninit O\n42\n'), {('whole', 'js'): 'DIFFERS'})
    case('teq-run-timeout', m_run('whole', 'jvm', rc=124, timeout=True, stdout='start\n'),
         {('whole', 'jvm'): 'NOT JUDGED'})
    case('teq-run-timeout-rc-only', m_run('products', 'interp', rc=124, timeout=True, stdout=GOOD),
         {('products', 'interp'): 'NOT JUDGED'})

    def build_timeout(T, S, F, cid):
        leg = leg_of(T[cid], 'products', 'js')
        leg['steps'][1].update(rc=124, timeout=True)
        del leg['steps'][2:]
    case('teq-build-timeout', build_timeout, {('products', 'js'): 'NOT JUDGED'})

    def sc_run_timeout(T, S, F, cid):
        S[(cid, 'jvm-apart')]['run'].update(rc=124, timeout=True, stdout='')
    case('scalac-run-timeout', sc_run_timeout, {('products', 'jvm'): 'NOT JUDGED', ('products', 'interp'): 'NOT JUDGED'})

    def sc_driver_timeout(T, S, F, cid):
        S[(cid, 'sjs-whole')]['run'].update(driver_timeout=True, segment='cut')
    case('scalac-driver-timeout', sc_driver_timeout, {('whole', 'js'): 'NOT JUDGED'})

    def sc_segment_missing(T, S, F, cid):
        S[(cid, 'sjs-apart')]['run'].update(segment='missing', stdout='')
    case('scalac-segment-missing', sc_segment_missing, {('products', 'js'): 'NOT JUDGED'})

    def sc_compile_timeout(T, S, F, cid):
        S[(cid, 'jvm-whole')]['compile'] = {'status': 'timeout', 'errors': ''}
        S[(cid, 'jvm-whole')]['run'] = None
    case('scalac-compile-timeout', sc_compile_timeout, {('whole', 'jvm'): 'NOT JUDGED', ('whole', 'interp'): 'NOT JUDGED'})
    case('teq-wrong-value', m_run('whole', 'interp', stdout='start\ninit H\ninit O\n41\nend\n'),
         {('whole', 'interp'): 'DIFFERS'})
    case('teq-doubled-effect', m_run('products', 'jvm', stdout='start\ninit H\ninit H\ninit O\n42\nend\n'),
         {('products', 'jvm'): 'DIFFERS'})
    case('teq-skipped-effect', m_run('products', 'js', stdout='start\ninit O\n42\nend\n'),
         {('products', 'js'): 'DIFFERS'})
    case('teq-reordered-effect', m_run('whole', 'js', stdout='start\ninit O\ninit H\n42\nend\n'),
         {('whole', 'js'): 'DIFFERS'})
    case('teq-dup-leg', lambda T, S, F, cid: T[cid]['legs'].append(copy.deepcopy(leg_of(T[cid], 'whole', 'jvm'))),
         {('whole', 'jvm'): 'NOT JUDGED'}, ['duplicated record'])
    case('stray-cell', lambda T, S, F, cid: F.update({('teq-extra', 'zz_not_in_manifest'):
                                                     json.dumps(good_teq('master', 'zz_not_in_manifest',
                                                                         SELF_MANIFEST))}),
         problems=['stray record'])
    case('stray-leg', lambda T, S, F, cid: T[cid]['legs'].append(dict(good_leg('whole', 'jvm'), build='bogus')),
         problems=['stray leg'])
    case('scalac-names-other-cell', lambda T, S, F, cid: S[(cid, 'sjs-whole')].update(cell='c_other'),
         {('whole', 'js'): 'NOT JUDGED'}, ['stray record'])
    case('leftover-part', lambda T, S, F, cid: F.update({('part', cid): '{"cell": '}), problems=['unfinished write'])

    def teq_build_fail(b, t, rc, stderr):
        def f(T, S, F, cid):
            leg = leg_of(T[cid], b, t)
            idx = 0 if b == 'whole' else 1
            leg['steps'][idx].update(rc=rc, stderr=stderr)
            del leg['steps'][idx + 1:]
        return f
    case('teq-panic-build', teq_build_fail('whole', 'jvm', 101, "thread 'main' panicked at src/typer.rs:1:1:\nboom\n"),
         {('whole', 'jvm'): 'NOT JUDGED'})
    case('teq-internal-error', teq_build_fail('whole', 'js', 1, 'Main.scala:4:5: error: internal error: no tree\n'),
         {('whole', 'js'): 'NOT JUDGED'})
    case('teq-refused', teq_build_fail('whole', 'jvm', 1,
                                       'Main.scala:4:13: error: value get is not a member of O\n1 error found\n'),
         {('whole', 'jvm'): 'REFUSED'})
    case('teq-unclassified-fail', teq_build_fail('whole', 'js', 1, 'something odd\n'), {('whole', 'js'): 'NOT JUDGED'})

    def lib_fail(rc, stderr):
        def f(T, S, F, cid):
            leg = leg_of(T[cid], 'products', 'jvm')
            leg['steps'][0].update(rc=rc, stderr=stderr)
            del leg['steps'][1:]
        return f
    case('teq-lib-refused', lib_fail(1, 'Lib.scala:3:3: error: bad\n1 error found\n'), {('products', 'jvm'): 'REFUSED'})
    case('teq-lib-panic', lib_fail(101, "thread 'main' panicked at src/x.rs:2:2\n"), {('products', 'jvm'): 'NOT JUDGED'})

    def sc_refuses(T, S, F, cid):
        for o in SELF_MANIFEST['oracles']:
            S[(cid, o)]['compile'] = {'status': 'refused', 'errors': '-- Error: src/%s/Main.scala:3:3 bad' % cid}
            S[(cid, o)]['run'] = None
    case('scalac-refuses', sc_refuses, default='scalac REFUSES')

    def sc_refuses_teq_missing(T, S, F, cid):
        sc_refuses(T, S, F, cid)
        T[cid]['legs'].remove(leg_of(T[cid], 'whole', 'jvm'))
    case('scalac-refuses-teq-missing', sc_refuses_teq_missing, {('whole', 'jvm'): 'NOT JUDGED'},
         ['missing record'], default='scalac REFUSES')
    case('interp-exit3', m_run('whole', 'interp', rc=3, stdout='start\n', stderr='unsupported: x\n'),
         {('whole', 'interp'): 'NOT JUDGED'})
    case('interp-panic', m_run('products', 'interp', rc=101, stdout='', stderr="thread 'main' panicked at a.rs\n"),
         {('products', 'interp'): 'NOT JUDGED'})
    case('interp-refused', m_run('whole', 'interp', rc=1, stdout='',
                                 stderr='Main.scala:4:13: error: value get is not a member of O\n1 error found\n'),
         {('whole', 'interp'): 'REFUSED'})
    case('npe-teq-only', m_run('whole', 'jvm', rc=1, stdout='start\ninit H\n', stderr=NPE_JVM),
         {('whole', 'jvm'): 'DIFFERS'})
    case('npe-teq-node-only', m_run('products', 'js', rc=1, stdout='start\ninit H\n', stderr=NPE_NODE),
         {('products', 'js'): 'DIFFERS'})

    def npe_both(T, S, F, cid):
        S[(cid, 'jvm-whole')]['run'].update(rc=1, stdout='start\ninit H\n', stderr=NPE_JVM)
        S[(cid, 'sjs-whole')]['run'].update(stdout='start\ninit H\nTHREW scala.scalajs.js.JavaScriptException: '
                                                   "TypeError: Cannot read properties of null (reading 'n')\n")
        leg_of(T[cid], 'whole', 'jvm')['steps'][-1].update(rc=1, stdout='start\ninit H\n', stderr=NPE_JVM)
        leg_of(T[cid], 'whole', 'js')['steps'][-1].update(rc=1, stdout='start\ninit H\n', stderr=NPE_NODE)
        leg_of(T[cid], 'whole', 'interp')['steps'][-1].update(rc=1, stdout='start\ninit H\n', stderr=NPE_JVM)
    case('npe-both', npe_both)

    # the program's stderr and stdout's bytes (the review's item 2): a program that writes "err:40" on standard error
    # in scalac's run and nothing in teq's differs; so do trailing spaces teq's stdout adds; the runtime's own line
    # (a VM warning) is set apart
    def stderr_deleted(T, S, F, cid):
        S[(cid, 'jvm-whole')]['run'].update(stderr='err:40\n')
    case('stderr-deleted', stderr_deleted, expect={('whole', 'jvm'): 'DIFFERS', ('whole', 'interp'): 'DIFFERS'})

    def stdout_trailing_spaces(T, S, F, cid):
        leg_of(T[cid], 'whole', 'jvm')['steps'][-1].update(stdout=GOOD.replace('\n', '   \n'))
    case('stdout-trailing-spaces', stdout_trailing_spaces, expect={('whole', 'jvm'): 'DIFFERS'})

    def stderr_runtime_noise(T, S, F, cid):
        leg_of(T[cid], 'whole', 'jvm')['steps'][-1].update(
            stderr='OpenJDK 64-Bit Server VM warning: Sharing is only supported for boot loader classes\n')
    case('stderr-runtime-noise', stderr_runtime_noise)

    def npe_scalac_only(T, S, F, cid):
        S[(cid, 'jvm-apart')]['run'].update(rc=1, stdout='start\ninit H\n', stderr=NPE_JVM)
    case('npe-scalac-only', npe_scalac_only, {('products', 'jvm'): 'DIFFERS', ('products', 'interp'): 'DIFFERS'})
    case('capture-truncated', m_run('whole', 'jvm', stdout_truncated=True), {('whole', 'jvm'): 'NOT JUDGED'})
    case('other-throw-vs-ok', m_run('whole', 'js', rc=1, stdout='start\n',
                                    stderr='TypeError: $m_Lp_O$ is not a function\n'), {('whole', 'js'): 'DIFFERS'})
    case('exit-code-differs', m_run('products', 'jvm', rc=2), {('products', 'jvm'): 'DIFFERS'})
    return cases


def planted_cases_places():
    """Records that say where they ran, in planted_cases' form: a teq record naming a home directory, a scalac
    record naming a temporary one."""
    def teq_home(T, S, F, cid):
        leg_of(T[cid], 'whole', 'jvm')['steps'][-1]['cmd'] = ['/home/' + 'someone/bin/teq', 'run']

    def scalac_tmp(T, S, F, cid):
        S[(cid, 'sjs-apart')]['run']['cmd'] = ['/tmp/' + 'scalac-run/node', 'main.js']
    return [('teq-machine-path', teq_home, {}, ['machine path'], 'NOT JUDGED'),
            ('scalac-machine-path', scalac_tmp, {('products', 'js'): 'NOT JUDGED'}, ['machine path'], 'AS SCALAC')]


SELF_MANIFEST = {'builds': ['whole', 'products'], 'targets': ['jvm', 'js', 'interp'],
                 'oracles': ['jvm-whole', 'jvm-apart', 'sjs-whole', 'sjs-apart'], 'binaries': ['master'], 'cells': [],
                 'table': 'selftest'}


def names_cell(cid, problem):
    return re.search(r'(?<!\w)%s(?!\w)' % re.escape(cid), problem) is not None


PLANTED_BINARY = 'planted-binary-digest'
# run.py's binary-<who>.json: its fields, and each side's (the binary at the run's start and finish)
HEADER_KEYS = {'who', 'start', 'finish', 'cells', 'jobs', 'changed', 'not_whole', 'end'}   # end: read_json's mark
SIDE_KEYS = {'sha256', 'size'}


def planted_header(cells, **change):
    """A whole run header (run.py's binary-<who>.json) for `cells` records, with `change` applied."""
    side = {'sha256': PLANTED_BINARY, 'size': 1}
    head = {'who': 'master', 'start': dict(side), 'finish': dict(side), 'cells': cells, 'jobs': 1,
            'changed': False, 'not_whole': [], 'end': 'END'}
    head.update(change)
    return head


def write_planted(root, T, S, F):
    (root / 'records' / 'master').mkdir(parents=True)
    # the cells the run made: the planted stray (zz_not_in_manifest) is no cell of the manifest
    stems = {c for c in set(T) | {k[1] for k in F if k[0] in ('teq', 'teq-extra')} if not c.startswith('zz_')}
    (root / 'records' / 'binary-master.json').write_text(json.dumps(planted_header(len(stems))))
    for cid, rec in T.items():
        rec = dict(rec) if isinstance(rec, dict) else rec
        src = root / 'src' / cid
        src.mkdir(parents=True, exist_ok=True)
        (src / 'Lib.scala').write_text('package %s\nobject O\n' % cid)
        (src / 'Main.scala').write_text('package %s\n@main def run(): Unit = println(42)\n' % cid)
        if isinstance(rec, dict):
            rec['binary'] = PLANTED_BINARY
            if ('no-sources', cid) not in F:
                rec['sources'] = sources_digest(src)
        if ('src', cid) in F:   # the source rewritten after its record was made
            (src / 'Main.scala').write_text(F[('src', cid)])
        (root / 'records' / 'master' / (cid + '.json')).write_text(json.dumps(rec))
    for (cid, o), rec in S.items():
        d = root / 'records' / 'scalac' / o
        d.mkdir(parents=True, exist_ok=True)
        (d / (cid + '.json')).write_text(json.dumps(rec))
    for key, text in F.items():
        if key[0] == 'teq':
            (root / 'records' / 'master' / (key[1] + '.json')).write_text(text)
        elif key[0] == 'teq-extra':
            (root / 'records' / 'master' / (key[1] + '.json')).write_text(text)
        elif key[0] == 'part':
            (root / 'records' / 'master' / (key[1] + '.json.part')).write_text(text)
        elif key[0] in ('src', 'no-sources'):
            pass
        else:
            (root / 'records' / 'scalac' / key[2] / (key[1] + '.json')).write_text(text)


def check_case(name, cid, man, got, problems, expect, probs, default):
    """-> what a case's legs and problems got wrong."""
    bad = []
    for b in man['builds']:
        for t in man['targets']:
            want = expect.get((b, t), default)
            if got.get((cid, b, t)) != want:
                bad.append('%s %s: got %s, want %s' % (b, t, got.get((cid, b, t)), want))
    mine = [p for p in problems if names_cell(cid, p) or (name == 'stray-cell' and 'zz_not_in_manifest' in p)]
    for p in probs:
        if not any(p in q for q in mine):
            bad.append('problem %r not reported' % p)
    if not probs and mine:
        bad.append('unexpected problems: %s' % mine)
    return bad


def self_test():
    """-> (groups, wrong): groups [(what, cases)], wrong [(case, what it got wrong)]."""
    with tempfile.TemporaryDirectory(prefix='inline-bindings-judge.') as tmp:
        return self_test_in(pathlib.Path(tmp))


def self_test_in(tmp):
    root = tmp / 'planted'
    cases = planted_cases()
    places = planted_cases_places()
    man = copy.deepcopy(SELF_MANIFEST)
    every = cases + places
    man['cells'] = [{'id': 'st_%d' % i, 'recv': '-', 'obj': '-', 'body': name} for i, (name, *_r) in enumerate(every)]
    T, S, F = {}, {}, {}
    for c in man['cells']:
        T[c['id']] = good_teq('master', c['id'], man)
        for o in man['oracles']:
            S[(c['id'], o)] = good_scalac(c['id'], o)
    for i, (name, mutate, *_r) in enumerate(every):
        mutate(T, S, F, 'st_%d' % i)
    write_planted(root, T, S, F)
    rows, problems = judge(root, man)
    got = {(r['cell'], r['build'], r['target']): r['master_verdict'] for r in rows}
    wrong = []
    for i, (name, mutate, expect, probs, default) in enumerate(every):
        bad = check_case(name, 'st_%d' % i, man, got, problems, expect, probs, default)
        if bad:
            wrong.append((name, bad))
    # unit checks of the build-step classifier on the scalac jar step and the oracle map
    if classify_build_failure({'name': 'scalac-jar', 'rc': 1, 'stderr': 'scalac jar missing', 'stdout': ''})[0] != \
            'NOT JUDGED':
        wrong.append(('scalac-jar-missing-step', ['not NOT JUDGED']))
    if [oracle_for(b, t) for b, t in (('whole', 'jvm'), ('teqjar', 'interp'), ('scalacjar', 'js'), ('whole', 'js'))] \
            != ['jvm-whole', 'jvm-apart', 'sjs-apart', 'sjs-whole']:
        wrong.append(('oracle-map', ['wrong']))
    cid_of = {name: 'st_%d' % i for i, (name, *_r) in enumerate(every)}
    # a problem no planted case accounts for is the self-test's own failure (a check that fires on good records)
    stray = [p for p in problems if not any(names_cell('st_%d' % i, p) for i in range(len(every)))
             and 'zz_not_in_manifest' not in p]
    if stray:
        wrong.append(('no-unexpected-problem', stray[:5]))
    groups = [('of the judging (%d planted records, 2 unit checks)' % len(cases), len(cases) + 2),
              ('of machine paths', len(places)),
              ('of the oracle tsv', oracle_cases(tmp, root, man, got, cid_of, wrong)),
              ('of pins', pin_cases(tmp, man, rows, cid_of, wrong)),
              ('of the record', record_cases(man, rows, got, cid_of, wrong)),
              ('of the list held leg by leg', hold_cases(tmp, wrong)),
              ('of provenance', provenance_cases(tmp, wrong)),
              ('of --add refusing a regression', regression_cases(wrong)),
              ('of a run of zero cells', zero_cell_cases(wrong))]
    return groups, wrong


def provenance_cases(tmp, wrong):
    """The run's header and the oracle's, planted whole and broken (the review's reproducers, item 3): each broken one
    must be a problem, the whole ones none."""
    n = 0
    base = tmp / 'provenance'
    for name, header, binaries in (
            ('whole', planted_header(2), [PLANTED_BINARY, PLANTED_BINARY]),
            ('header-cut', '{', [PLANTED_BINARY, PLANTED_BINARY]),
            ('header-missing', None, [PLANTED_BINARY, PLANTED_BINARY]),
            ('header-empty', '', [PLANTED_BINARY, PLANTED_BINARY]),
            ('changed', planted_header(2, changed=True), [PLANTED_BINARY, PLANTED_BINARY]),
            ('start-finish-differ', planted_header(2, finish={'sha256': 'other', 'size': 1}), [PLANTED_BINARY, PLANTED_BINARY]),
            ('not-whole', planted_header(2, not_whole=['c0']), [PLANTED_BINARY, PLANTED_BINARY]),
            ('zero-cells', planted_header(0), [PLANTED_BINARY, PLANTED_BINARY]),
            ('cells-differ', planted_header(5), [PLANTED_BINARY, PLANTED_BINARY]),
            ('header-version', planted_header(2, start={'sha256': PLANTED_BINARY, 'size': 1, 'version': 'teq 9.9.9 other'}),
             [PLANTED_BINARY, PLANTED_BINARY]),
            ('header-field-not-read', planted_header(2, label='a field nothing reads'), [PLANTED_BINARY, PLANTED_BINARY]),
            ('header-side-missing-size', planted_header(2, finish={'sha256': PLANTED_BINARY}), [PLANTED_BINARY, PLANTED_BINARY]),
            ('record-of-another-binary', planted_header(2), [PLANTED_BINARY, 'another'])):
        d = base / name / 'records'
        (d / 'master').mkdir(parents=True)
        if header is not None:
            (d / 'binary-master.json').write_text(header if isinstance(header, str) else json.dumps(header))
        by_cell = {}
        for i, b in enumerate(binaries):
            by_cell['c%d' % i] = ('BOUND', b)
        got = provenance_problems(d, 'master', by_cell)
        if (name == 'whole') == bool(got):
            wrong.append(('provenance-' + name, got or ['no problem']))
        n += 1
    man = {'cells': [{'id': 'c0'}], 'oracles': ['jvm-whole'], 'table': 'planted'}
    good = oracle_header(man) + '\n' + 'c0\tjvm-whole\tanswer\tok\t["x"]\t[]\n'
    for name, text in (('oracle-whole', good),
                       ('oracle-header-removed', good.split('\n', 1)[1]),
                       ('oracle-release-0.0.0', good.replace('scalac %s' % SCALAC_RELEASE, 'scalac 0.0.0', 1)),
                       ('oracle-another-table', good.replace('the planted table', 'the where table', 1)),
                       ('oracle-another-schema', good.replace(', output', ', outputs', 1))):
        p = tmp / ('%s.tsv' % name)
        p.write_text(text, encoding='utf-8')
        _s, probs = read_oracle_tsv(p, man)
        hdr = [q for q in probs if q.startswith('oracle header')]
        if (name == 'oracle-whole') == bool(hdr):
            wrong.append((name, hdr or ['no header problem']))
        n += 1
    return n


def regression_cases(wrong):
    """The plant: a cell the board holds as passing fails now; --add must refuse it. A control: a new failure."""
    board = '# test\tverdict\tthe other ways\tthe first line of the difference\nc_pass\tpass\t-\t\nc_fail\tfail\t-\tx\n'
    if regressions(board, 'fail c_pass\tdiffers\n') != ['c_pass']:
        wrong.append(('add-regression', ['a passing cell failing now was not refused']))
    if regressions(board, 'fail c_new\tdiffers\nfail c_fail\tdiffers\npass c_pass\n'):
        wrong.append(('add-new-failure', ['a new or listed failure was refused']))
    return 2


def zero_cell_cases(wrong):
    """The plant: a judged run of no cell; the control: one cell judged."""
    if not zero_cells([]):
        wrong.append(('zero-cells', ['a run of zero cells passed']))
    if zero_cells([{'cell': 'c'}]):
        wrong.append(('one-cell', ['a run of one cell was refused']))
    return 2


def hold_cases(tmp, wrong):
    """Listed lines held to a run's, leg by leg: the same; a leg away from as-scalac; a leg from differs to refused;
    legs now as scalac (written again by --update); a line of the legs in another order; a line too short and one
    with a word no verdict; a listed cell and an unlisted one with a leg not judged; a cell passing and one unlisted
    failing (pending.py's); a listed cell the run lacks. Then through tests/support/pending.py's own list in a scratch directory: --update writes the improved
    line alone, and a cell that passes leaves the list by --update and fails the run without it. -> cases."""
    names = ['whole:jvm', 'whole:js', 'whole:interp', 'products:jvm', 'products:js', 'products:interp']
    # a failing leg's token binds its observation's digest and the oracle's (leg_token): D another wrong answer than
    # D2 under the same word (the review's item 1: stdout "999" where the list holds another wrong output)
    A, D, R = 'as-scalac', 'differs:0123456789ab:ba9876543210', 'refused:00000000aaaa:ba9876543210'
    D2 = 'differs:fedcba987654:ba9876543210'
    listed = {'h_same': [D, D, D, A, A, A], 'h_away': [A, A, A, D, D, D], 'h_lateral': [D] * 6, 'h_better': [D] * 6,
              'h_order': [A, A, A, D, D, D], 'h_short': [D] * 5, 'h_word': [D] * 5 + ['DIFFERS'], 'h_skip': [D] * 6,
              'h_gone': [D] * 6, 'h_left': [D] * 6, 'h_other_wrong': [D] * 6, 'h_bare_word': [D] * 5 + ['differs']}
    listed = {c: ' '.join(w) for c, w in listed.items()}
    run = {'h_same': ('fail', [D, D, D, A, A, A]), 'h_away': ('fail', [A, D, A, D, D, D]),
           'h_lateral': ('fail', [D, D, D, R, D, D]), 'h_better': ('fail', [D, D, D, A, A, A]),
           'h_order': ('fail', [D, D, D, A, A, A]), 'h_short': ('fail', [D] * 6), 'h_word': ('fail', [D] * 6),
           'h_skip': ('skip', ['not', 'judged:', 'whole:jvm']), 'h_left': ('pass', []), 'h_new': ('fail', [D] * 6),
           'h_skip_new': ('skip', ['not', 'judged:', 'products:js']), 'h_other_wrong': ('fail', [D2] + [D] * 5),
           'h_bare_word': ('fail', [D] * 6)}
    run = {c: (v, ' '.join(w)) for c, (v, w) in run.items()}
    results = ''.join('%s %s%s\n' % (v, c, '\t' + n if n else '') for c, (v, n) in run.items())
    problems, improved = hold(listed, results, names)

    def said(cell, ps=None):
        return ' | '.join(p for p in (problems if ps is None else ps) if p.split(':')[0] == cell)
    checks = [
        ('hold-same', not said('h_same')),
        ('hold-away-from-as-scalac', 'whole:js as-scalac -> %s (away from as-scalac)' % D in said('h_away')
         and said('h_away').count('->') == 1 and 'h_away' not in improved),
        ('hold-differs-to-refused', 'products:jvm %s -> %s' % (D, R) in said('h_lateral')
         and 'away' not in said('h_lateral') and 'h_lateral' not in improved),
        ('hold-improved', 'products:js %s -> as-scalac' % D in said('h_better')
         and improved.get('h_better') == run['h_better'][1]),
        ('hold-wrong-order', said('h_order').count('->') == 6 and 'h_order' not in improved),
        ('hold-not-a-line', 'is not 6 legs' in said('h_short') and 'is not 6 legs' in said('h_word')
         and 'is not 6 legs' in said('h_bare_word')),
        ('hold-another-wrong-answer', 'whole:jvm %s -> %s (another observation)' % (D, D2) in said('h_other_wrong')
         and 'h_other_wrong' not in improved),
        ('hold-not-judged', 'not judged: whole:jvm on this run (listed: ' in said('h_skip')
         and 'not judged: products:js on this run (unlisted)' in said('h_skip_new')
         and 'h_skip' not in improved and 'h_skip_new' not in improved),
        ('hold-pending-own', not said('h_left') and not said('h_new')),
        ('hold-listed-gone', 'no cell of the run' in said('h_gone')),
        ('hold-problems-only-these', sorted({p.split(':')[0] for p in problems}) == sorted(
            ['h_away', 'h_lateral', 'h_better', 'h_order', 'h_short', 'h_word', 'h_gone', 'h_skip', 'h_skip_new',
             'h_other_wrong', 'h_bare_word'])),
    ]
    pending = pending_module()
    saved = pending.DIR
    try:
        pending.DIR = str(tmp / 'pending')
        pending.write('selftest-hold', listed)
        left = hold_list('selftest-hold', results, names, update=True, out=io.StringIO())
        after = pending.read('selftest-hold')
        again, _ = hold(after, results, names)
        checks.append(('hold-update-writes-improved-alone',
                       after['h_better'] == run['h_better'][1] and not said('h_better', again)
                       and not said('h_better', left) and said('h_away', left) and said('h_lateral', left)
                       and all(after[c] == listed[c] for c in listed if c != 'h_better')))
        ran = {c for c, (v, _n) in run.items() if v in ('pass', 'fail')}
        failing = {c: n for c, (v, n) in run.items() if v == 'fail'}
        plain = pending.hold('selftest-hold', ran, failing, update=False, out=io.StringIO())
        kept = 'h_left' in pending.read('selftest-hold')
        pending.hold('selftest-hold', ran, failing, update=True, out=io.StringIO())
        checks.append(('hold-cell-leaves-list', not plain and kept and 'h_left' not in pending.read('selftest-hold')))
    finally:
        pending.DIR = saved
    for name, ok in checks:
        if not ok:
            wrong.append((name, ['problems: %s; improved: %s' % (problems, improved)]))
    return len(checks)


def oracle_cases(tmp, planted, man, got, cid_of, wrong):
    """The oracle's tsv written from the planted records and judged again: the same verdict on every leg, and the
    oracle answers not judged named and not written. Then a table of good cells whose tsv lacks a line, holds one
    twice, a stray one of a cell and of an oracle, one with a machine's path, a cut one; and its tsv missing.
    -> the number of cases."""
    _t, scalac, _p = load(planted, man)
    text, written = oracle_tsv(man, scalac)
    tsv = tmp / 'planted.tsv'
    tsv.write_text(text)
    rows, _p = judge(planted, man, oracle=tsv)
    again = {(r['cell'], r['build'], r['target']): r['master_verdict'] for r in rows}
    bad = ['%s %s %s: records %s, tsv %s' % (k + (got[k], again.get(k))) for k in sorted(got) if again.get(k) != got[k]]
    if not any('oracle not written' in p and names_cell(cid_of['scalac-run-timeout'], p) for p in written):
        bad.append('an oracle answer not judged is not named by the writer')
    if any(names_cell(cid_of['good'], p) for p in written):
        bad.append('a good oracle answer not written')
    if '\trefuses\t' not in text:
        bad.append('no refusal written')
    if bad:
        wrong.append(('oracle-tsv-round-trip', bad))

    root = tmp / 'oracle'
    names = ['oracle-good', 'oracle-line-missing', 'oracle-line-twice', 'oracle-line-stray-cell',
             'oracle-line-stray-oracle', 'oracle-line-machine-path', 'oracle-line-cut']
    om = copy.deepcopy(SELF_MANIFEST)
    om['cells'] = [{'id': 'ot_%d' % i, 'recv': '-', 'obj': '-', 'body': name} for i, name in enumerate(names)]
    T, S = {}, {}
    for c in om['cells']:
        T[c['id']] = good_teq('master', c['id'], om)
        for o in om['oracles']:
            S[(c['id'], o)] = good_scalac(c['id'], o)
    write_planted(root, T, S, {})
    _t, scalac, _p = load(root, om)
    text, written = oracle_tsv(om, scalac)
    lines = text.split('\n')

    def at(cid, o):
        return next(i for i, ln in enumerate(lines) if ln.startswith('%s\t%s\t' % (cid, o)))
    lines.append(lines[at('ot_2', 'sjs-whole')])
    lines.append('zz_stray\tjvm-whole\tanswer\tok\t[]')
    lines.append(lines[at('ot_4', 'jvm-whole')].replace('\tjvm-whole\t', '\tjvm-sideways\t'))
    i = at('ot_5', 'jvm-apart')
    lines[i] = lines[i].replace('"end"', '"/tmp/' + 'scalac-run/end"')
    i = at('ot_6', 'sjs-apart')
    lines[i] = '\t'.join(lines[i].split('\t')[:3])
    i = at('ot_6', 'sjs-whole')
    lines[i] = lines[i].replace('\tanswer\t', '\tanswered\t')
    del lines[at('ot_1', 'jvm-whole')]
    tsv = tmp / 'oracle.tsv'
    tsv.write_text('\n'.join(lines))
    rows, problems = judge(root, om, oracle=tsv)
    got = {(r['cell'], r['build'], r['target']): r['master_verdict'] for r in rows}
    expect = {'oracle-good': ({}, []),
              'oracle-line-missing': ({('whole', 'jvm'): 'NOT JUDGED', ('whole', 'interp'): 'NOT JUDGED'},
                                      ['missing scalac record']),
              'oracle-line-twice': ({('whole', 'js'): 'NOT JUDGED'}, ['duplicated oracle line']),
              'oracle-line-stray-cell': ({}, []),
              'oracle-line-stray-oracle': ({}, ['stray oracle line']),
              'oracle-line-machine-path': ({('products', 'jvm'): 'NOT JUDGED', ('products', 'interp'): 'NOT JUDGED'},
                                           ['machine path']),
              'oracle-line-cut': ({('products', 'js'): 'NOT JUDGED', ('whole', 'js'): 'NOT JUDGED'},
                                  ['cut oracle line'])}
    for i, name in enumerate(names):
        bad = check_case(name, 'ot_%d' % i, om, got, problems, expect[name][0], expect[name][1], 'AS SCALAC')
        if name == 'oracle-good' and written:
            bad.append('the writer named problems of good records: %s' % written)
        if name == 'oracle-line-stray-cell' and not any('stray oracle line' in p and 'zz_stray' in p for p in problems):
            bad.append('the stray line of a cell not in the manifest is not reported')
        if bad:
            wrong.append((name, bad))

    rows, problems = judge(root, om, oracle=tmp / 'absent.tsv')
    bad = ['%s %s %s: %s' % (r['cell'], r['build'], r['target'], r['master_verdict']) for r in rows
           if r['master_verdict'] != 'NOT JUDGED']
    if 'oracle tsv missing: absent.tsv' not in problems:
        bad.append('the missing tsv is not reported')
    if bad:
        wrong.append(('oracle-tsv-missing', bad))
    return 1 + len(names) + 1


def pin_cases(tmp, man, rows, cid_of, wrong):
    """Pins of the planted table: one of a good cell and one of another table's (no problem), one of an absent
    cell, one of a cell not judged, one of an unknown table; and the pins' tsv missing. -> the number of cases."""
    pins = tmp / 'pins.tsv'
    pins.write_text('# function\tplace\ttable\tcell\n'
                    'A1 good\tInliner.scala:1\tselftest\t%s\n' % cid_of['good'] +
                    'A2 elsewhere\tInliner.scala:2\twhere\tw_not_here\n'
                    'A3 absent\tInliner.scala:3\tselftest\tst_absent\n'
                    'A4 unjudged\tInliner.scala:4\tselftest\t%s\n' % cid_of['teq-missing-file'] +
                    'A5 unknown\tInliner.scala:5\tnowhere\t%s\n' % cid_of['good'])
    problems = check_pins(pins, man, rows)
    checks = [('pin-absent-cell', any('pin names an absent cell' in p and 'A3 absent' in p and 'st_absent' in p
                                      for p in problems)),
              ('pin-unjudged-cell', any('pin names a cell not judged' in p and 'A4 unjudged' in p for p in problems)),
              ('pin-unknown-table', any('pin of an unknown table' in p and 'A5 unknown' in p for p in problems)),
              ('pin-quiet', len(problems) == 3 and not any('A1 ' in p or 'A2 ' in p for p in problems)),
              ('pins-missing', check_pins(tmp / 'absent-pins.tsv', man, rows) == ['pins tsv missing: absent-pins.tsv'])]
    for name, ok in checks:
        if not ok:
            wrong.append((name, ['problems: %s' % problems]))
    return len(checks)


def record_cases(man, rows, got, cid_of, wrong):
    """The planted table's record: its header, a cell's exact line, a good cell absent, the cells listed exactly those
    with a leg not as scalac, sorted, a tab and a word a leg (as tests/support/pending.py keeps a note); and its
    results lines. -> the number of cases."""
    lines = record_text(rows, man, 'master').rstrip('\n').split('\n')
    bad = []
    head = ('# selftest, master: a cell a line where a leg is not as scalac; its legs: '
            'whole:jvm whole:js whole:interp products:jvm products:js products:interp')
    if lines[0] != head:
        bad.append('header %r' % lines[0])
    body = lines[1:]
    want_words = ['as-scalac', 'as-scalac', 'differs', 'as-scalac', 'as-scalac', 'as-scalac']
    mine = [ln for ln in body if ln.split('\t')[0] == cid_of['teq-wrong-value']]
    if len(mine) != 1 or words_of(mine[0].split('\t')[1]) != want_words:
        bad.append('no line of %s with the words %s: %r' % (cid_of['teq-wrong-value'], want_words, mine))
    line = mine[0] if mine else '-' 
    if body != sorted(body):
        bad.append('lines not sorted')
    listed = {ln.split('\t')[0] for ln in body}
    departing = {c for (c, _b, _t), v in got.items() if v != 'AS SCALAC'}
    if listed != departing or cid_of['good'] in listed:
        bad.append('cells listed and not departing, or departing and not listed: %s' % sorted(listed ^ departing))
    for ln in body:
        _cell, _sep, note = ln.partition('\t')
        words = note.split(' ')
        if '\t' in note or ' '.join(note.split()) != note or len(words) != 6 or \
                not all(TOKEN_RE.match(w) for w in words):
            bad.append('line %r is not a cell, a tab and a token a leg (a verdict with its digests)' % ln)
    if bad:
        wrong.append(('record-format', bad))
    results = results_text(rows, man, 'master').rstrip('\n').split('\n')
    bad = []
    for want in ['pass ' + cid_of['good'], 'fail ' + line, 'skip %s\tnot judged: whole:jvm' % cid_of['teq-missing-file']]:
        if want not in results:
            bad.append('no line %r' % want)
    refuses = [r for r in results if r.startswith('fail %s\t' % cid_of['scalac-refuses'])]
    if len(refuses) != 1 or words_of(refuses[0].split('\t')[1]) != ['scalac-refuses'] * 6:
        bad.append('no fail line of %s with scalac-refuses on every leg: %r' % (cid_of['scalac-refuses'], refuses))
    if len(results) != len(man['cells']):
        bad.append('%d lines for %d cells' % (len(results), len(man['cells'])))
    if sorted(r[len('fail '):] for r in results if r.startswith('fail ')) != sorted(
            ln for ln in body if 'not-judged' not in ln):
        bad.append('the fail lines are not the record\'s lines of the cells judged')
    if bad:
        wrong.append(('results-lines', bad))
    return 2


# ---------------------------------------------------------------- output

VERDICTS = ['AS SCALAC', 'DIFFERS', 'REFUSED', 'scalac REFUSES', 'NOT JUDGED']
BASE_COLS = ['cell', 'recv', 'obj', 'body', 'build', 'target', 'oracle', 'scalac', 'scalac_oracles']


def cols_for(binaries):
    cols = list(BASE_COLS)
    for who in binaries:
        cols += [who + '_verdict', who, who + '_why']
    return cols


def tsv_cell(v):
    return str(v).replace('\t', ' ').replace('\n', ' | ')


def comparison_md(rows, binaries):
    """For each later binary against each earlier one: legs fixed, legs regressed (listed), and where the earlier
    pair's regressions stand now."""
    md = []
    short = lambda s: s.replace('|', '/')
    for i, new in enumerate(binaries):
        for old in binaries[:i]:
            fixed = [r for r in rows if r[old + '_verdict'] != 'AS SCALAC' and r[new + '_verdict'] == 'AS SCALAC']
            regr = [r for r in rows if r[old + '_verdict'] == 'AS SCALAC' and r[new + '_verdict'] != 'AS SCALAC']
            changed = [r for r in rows if r[old + '_verdict'] != 'AS SCALAC' and r[new + '_verdict'] != 'AS SCALAC'
                       and r[old] != r[new]]
            md += ['', '## %s against %s: %d legs now as scalac, %d legs regress, %d departing legs changed output'
                   % (new, old, len(fixed), len(regr), len(changed)), '']
            if regr:
                md += ['| cell | build | target | %s | %s | scalac (oracle) |' % (new, old), '|---|---|---|---|---|---|']
                for r in regr:
                    md.append('| `%s` | %s | %s | %s: %s | %s | %s: %s |' % (
                        r['cell'], r['build'], r['target'], r[new + '_verdict'], short(r[new]), short(r[old]),
                        r['oracle'], short(r['scalac'])))
    if len(binaries) >= 3:
        a, b, c = binaries[0], binaries[1], binaries[2]
        prior = [r for r in rows if r[a + '_verdict'] == 'AS SCALAC' and r[b + '_verdict'] != 'AS SCALAC']
        now_ok = [r for r in prior if r[c + '_verdict'] == 'AS SCALAC']
        md += ['', '## The %d legs %s had as scalac and %s did not: %d now as scalac on %s' % (
            len(prior), a, b, len(now_ok), c), '']
        for r in prior:
            if r[c + '_verdict'] != 'AS SCALAC':
                md.append('- still departing: `%s` %s %s: %s: %s' % (r['cell'], r['build'], r['target'],
                                                                   r[c + '_verdict'], short(r[c])))
    return md


def write_outputs(rows, problems, manifest, selftest_line, out, suffix=''):
    cols = cols_for(manifest['binaries'])
    with open(out / ('table%s.tsv' % suffix), 'w') as f:
        f.write('\t'.join(cols) + '\n')
        for r in rows:
            f.write('\t'.join(tsv_cell(r.get(c, '')) for c in cols) + '\n')
    for who in manifest['binaries']:
        (out / ('record-%s%s.txt' % (who, suffix))).write_text(record_text(rows, manifest, who))
        (out / ('results-%s%s.txt' % (who, suffix))).write_text(results_text(rows, manifest, who))
    teqjar = ['The teqjar build is the library\'s teq --products directory zipped into a jar (JVM products for jvm, '
              'check products for js and interp); teq\'s `-o x.jar` jar carries no TASTy.'] \
        if 'teqjar' in manifest['builds'] else []
    md = ['# %s, the %s table: teq against scalac 3.8.4' % (
              'Inline method of a static object through a receiver', manifest.get('table', '-')), '',
          selftest_line, '',
          'Cells: %d (each a library file and a client file); legs per binary: %d (builds %s x targets %s).' % (
              len(manifest['cells']), len(rows), ', '.join(manifest['builds']), ', '.join(manifest['targets']))] + \
        teqjar + ['', '## Counts', '', '| binary | ' + ' | '.join(VERDICTS) + ' |',
                            '|---' * (len(VERDICTS) + 1) + '|']
    for who in manifest['binaries']:
        cnt = {v: 0 for v in VERDICTS}
        for r in rows:
            cnt[r[who + '_verdict']] += 1
        md.append('| %s | ' % who + ' | '.join(str(cnt[v]) for v in VERDICTS) + ' |')
    md += ['', '## Problems in the records (%d)' % len(problems), '']
    shown = problems[:60]
    md += ['- ' + p for p in shown]
    if len(problems) > len(shown):
        md.append('- ... %d more' % (len(problems) - len(shown)))
    dis = sorted({(r['cell'], r['scalac_oracles']) for r in rows if r['scalac_oracles'] != 'agree'})
    md += ['', '## Cells where scalac\'s own oracles disagree (%d)' % len(dis), '']
    md += ['- `%s`: %s' % d for d in dis]
    for who in manifest['binaries']:
        for v in ('DIFFERS', 'REFUSED', 'NOT JUDGED', 'scalac REFUSES'):
            sel = [r for r in rows if r[who + '_verdict'] == v]
            md += ['', '## %s: %s rows (%d)' % (who, v, len(sel)), '']
            if not sel:
                continue
            if v == 'NOT JUDGED':
                reasons = {}
                for r in sel:
                    reasons.setdefault(r[who + '_why'], []).append(r)
                for why, rs in sorted(reasons.items(), key=lambda kv: -len(kv[1])):
                    md.append('- %d x %s (e.g. `%s` %s %s)' % (len(rs), why, rs[0]['cell'], rs[0]['build'],
                                                              rs[0]['target']))
                continue
            md += ['| cell | build | target | teq | scalac (%s) |' % 'oracle', '|---|---|---|---|---|']
            for r in sel:
                md.append('| `%s` | %s | %s | %s | %s: %s |' % (r['cell'], r['build'], r['target'],
                                                               r[who].replace('|', '/'), r['oracle'],
                                                               r['scalac'].replace('|', '/')))
    md += comparison_md(rows, manifest['binaries'])
    (out / ('table%s.md' % suffix)).write_text('\n'.join(md) + '\n')


USAGE = ('usage: judge.py --self-test | <table> [--oracle <tsv>] [--pins <tsv>] [--binaries <a,b>] [--suffix -<x>] '
         '[--cells <a,b>] | <table> --write-oracle <tsv> | <table> --hold <suite> [--binaries <who>] [--update]')
OPTIONS = ('--oracle', '--pins', '--binaries', '--suffix', '--cells', '--write-oracle', '--hold',
           '--refuse-regressions')


def wrong_command(why):
    print('judge.py: %s\n%s' % (why, USAGE), file=sys.stderr)
    sys.exit(2)


def main():
    groups, wrong = self_test()
    n = sum(k for _, k in groups)
    line = 'judge self-test: %d cases, %d as expected; %s' % (n, n - len(wrong),
                                                             ', '.join('%d %s' % (k, what) for what, k in groups))
    print(line, flush=True)
    if wrong:
        for name, bad in wrong:
            print('  SELF-TEST WRONG: %s: %s' % (name, '; '.join(bad)))
        sys.exit(2)
    args = sys.argv[1:]
    if args == ['--self-test']:
        return
    opts, rest, flags = {}, [], set()
    while args:
        a = args.pop(0)
        if a in OPTIONS:
            if not args:
                wrong_command('%s without its value' % a)
            opts[a] = args.pop(0)
        elif a == '--update':
            flags.add(a)
        elif a.startswith('--'):
            wrong_command('no option %s' % a)
        else:
            rest.append(a)
    if len(rest) != 1:
        wrong_command('one table directory, not %d' % len(rest))
    work = pathlib.Path(rest[0])
    try:
        manifest = json.loads((work / 'manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        wrong_command('no manifest in %s (%s)' % (work, e))
    manifest.setdefault('table', work.name)
    if '--refuse-regressions' in opts:
        suite, who = opts['--refuse-regressions'], opts.get('--binaries', 'teq')
        board = pathlib.Path('tests/board/suites/%s.tsv' % suite)
        try:
            reg = regressions(board.read_text(encoding='utf-8'),
                              (work / ('results-%s.txt' % who)).read_text(encoding='utf-8'))
        except OSError as e:
            wrong_command('--refuse-regressions reads %s and the results: %s' % (board, e))
        for c in reg:
            print('  %s: the board holds it as passing and it fails now: a regression, never written into the list'
                  % c)
        print('%s: %s' % (suite, '%d regressions refused for --add' % len(reg) if reg
                          else 'no cell the board holds as passing fails'))
        sys.exit(1 if reg else 0)
    if '--update' in flags and '--hold' not in opts:
        wrong_command('--update goes with --hold')
    if '--hold' in opts:
        suite, who = opts['--hold'], opts.get('--binaries', 'teq')
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', suite) or ',' in who:
            wrong_command('--hold <suite> names one list, --binaries one binary')
        try:
            text = (work / ('results-%s.txt' % who)).read_text(encoding='utf-8')
        except OSError:
            wrong_command('no results-%s.txt in %s: judge the records first' % (who, work))
        problems = hold_list(suite, text, leg_names(manifest), update='--update' in flags)
        for p in problems[:60]:
            print('  ' + p)
        if len(problems) > 60:
            print('  ... %d more' % (len(problems) - 60))
        print('%s: %s' % (suite, '%d listed cells not as their lines in tests/pending/%s.txt' % (len(problems), suite)
                          if problems else 'each listed cell that failed has its listed verdict on every leg'))
        sys.exit(1 if problems else 0)
    if '--write-oracle' in opts:
        _t, scalac, problems = load(work, manifest)
        problems = [p for p in problems if 'scalac/' in p]
        text, more = oracle_tsv(manifest, scalac)
        problems += more
        pathlib.Path(opts['--write-oracle']).write_text(text, encoding='utf-8', errors='backslashreplace')
        print('oracle: %d lines, %d problems' % (text.count('\n') - 1, len(problems)))
        for p in problems[:60]:
            print('  ' + p)
        sys.exit(1 if problems else 0)
    if '--binaries' in opts:    # e.g. master,head,fix2: the binaries judged, in this order (coverage includes them)
        manifest['binaries'] = opts['--binaries'].split(',')
    suffix = opts.get('--suffix', '')
    if suffix and not re.fullmatch(r'-[a-z0-9]+', suffix):
        wrong_command('bad --suffix %r' % suffix)
    if '--cells' in opts:
        keep = set(opts['--cells'].split(','))
        manifest['cells'] = [c for c in manifest['cells'] if c['id'] in keep]
    rows, problems = judge(work, manifest, oracle=opts.get('--oracle'))
    problems += zero_cells(rows)
    if '--cells' in opts:   # a partial judge: records of cells outside the subset are not strays
        problems = [p for p in problems if 'cell not in the manifest' not in p]
    if '--pins' in opts:
        problems += check_pins(opts['--pins'], manifest, rows)
    out = work if '--cells' not in opts else work / 'tmp'
    out.mkdir(exist_ok=True)
    write_outputs(rows, problems, manifest, line, out, suffix)
    for who in manifest['binaries']:
        cnt = {v: 0 for v in VERDICTS}
        for r in rows:
            cnt[r[who + '_verdict']] += 1
        print(who, ', '.join('%s %d' % (v, cnt[v]) for v in VERDICTS))
    print('problems:', len(problems))
    sys.exit(1 if problems else 0)


if __name__ == '__main__':
    main()
