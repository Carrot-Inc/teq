"""The Java reader's broken inputs, the same for progress.py and judge.py: from 300 of the .java files of dotty's tests at
the tag ($SCALA3_TAG, else scala3-3.8.4 beside $SCALA3), taken in sorted order at an even stride, with a fixed seed:
each file cut after every k-th token (k the file's token count over 8), and each with one delimiter (a parenthesis,
bracket, brace, quote, or a comment's `/*`, `*/` or `//`) removed or doubled at 8 places drawn by the seed. Beside
them the sources of tests/java-reader/broken, each as it is, and one written here: a 5 MiB comment before a class.
Files are read and written byte for byte.
THE CORPUS a record was judged for: the tag checkout's commit and the names of the .java files under its tests/, the
set the sample is drawn from (its stride runs over all of them, so another set draws other files). judged.tsv's header
names it (commit, count, digest of the names) and judged-corpus.txt lists the names; progress.py refuses another corpus
by what differs before it samples (`corpus_faults`).
Each row binds its input's bytes (its last column, `input_digest`): progress.py refuses, before it samples, a row of
other bytes, a row with no input and an input with no row (`binding_faults`), an edit to this generator or to
tests/java-reader/broken included. `python3 corpus.py --self-test` judges planted corpora and planted rows."""
import collections, glob, hashlib, os, random, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BROKEN = os.path.join(HERE, 'broken')
CORPUS = os.path.join(HERE, 'judged-corpus.txt')
TOKEN = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|/\*.*?\*/|//[^\n]*|[A-Za-z_$][\w$]*|\d[\w.]*|\S', re.S)
DELIMS = ['(', ')', '[', ']', '{', '}', '"', "'", '/*', '*/', '//']
MAIN = 'object Main { def main(args: Array[String]): Unit = () }\n'


def tag():
    return os.environ.get('SCALA3_TAG') or os.path.join(os.path.dirname(os.environ.get('SCALA3', os.path.join(ROOT, '..', 'scala3'))), 'scala3-3.8.4')


def read(f):
    return open(f, encoding='utf-8', errors='surrogateescape', newline='').read()


def write(path, text):
    open(path, 'w', encoding='utf-8', errors='surrogateescape', newline='').write(text)


def utf8(text):
    try:
        text.encode('utf-8')
        return True
    except UnicodeEncodeError:
        return False


def drawn_from(at):
    """The names, relative to the tag checkout and sorted, of the .java files under its tests/: the set the sample is
    drawn from."""
    return sorted(os.path.relpath(f, at).replace(os.sep, '/') for f in glob.glob(os.path.join(at, 'tests', '**', '*.java'), recursive=True))


def commit_of(at):
    """The tag checkout's commit, or `none` where it is no git checkout."""
    try:
        r = subprocess.run(['git', '-C', at, 'rev-parse', 'HEAD'], capture_output=True, text=True, timeout=60)
        return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else 'none'
    except (OSError, subprocess.TimeoutExpired):
        return 'none'


def names_digest(names):
    return hashlib.sha1('\n'.join(names).encode('utf-8', 'surrogateescape')).hexdigest()[:16]


def corpus_line(commit, names):
    """judged.tsv's header line naming the corpus it was judged for."""
    return f'# corpus: tag {commit}, {len(names)} .java files under tests/, names digest {names_digest(names)} (judged-corpus.txt lists them)'


CORPUS_LINE = re.compile(r'^# corpus: tag (\S+), (\d+) \.java files under tests/, names digest ([0-9a-f]{16})', re.M)


def manifest_faults(listed_names, count, digest):
    """What leaves judged-corpus.txt (its names in order, None where the file is missing) apart from the corpus
    judged.tsv's header names (`count` names, `digest`), read on its own, whatever the checkout holds: each a fault's
    words, none where it is the header's."""
    if listed_names is None:
        return ['judged-corpus.txt is missing (judge.py writes it again)']
    out = []
    if len(listed_names) != count:
        out.append(f'judged-corpus.txt lists {len(listed_names)} names, the header {count}')
    twice = sorted(n for n, k in collections.Counter(listed_names).items() if k > 1)
    if twice:
        out.append(f'judged-corpus.txt lists {len(twice)} names twice: ' + ', '.join(twice[:5]))
    if listed_names != sorted(listed_names):
        out.append('judged-corpus.txt is not in sorted order')
    if names_digest(listed_names) != digest:
        out.append(f'judged-corpus.txt\'s names digest {names_digest(listed_names)}, the header {digest}')
    return out


def corpus_faults(judged_text, listed_names, commit, names):
    """What differs between the corpus judged.tsv's header names (its commit, the count and digest of its names,
    judged-corpus.txt's names, checked against the header on their own) and this checkout's: each a fault's words,
    none where they agree. `listed_names` is None where judged-corpus.txt is missing."""
    m = CORPUS_LINE.search(judged_text)
    if not m:
        return ['judged.tsv names no corpus it was judged for (judge.py writes it again)']
    out = []
    if m.group(1) != commit:
        out.append(f'the tag checkout is at {commit}, judged at {m.group(1)}')
    listed_bad = manifest_faults(listed_names, int(m.group(2)), m.group(3))
    out += listed_bad
    if m.group(3) != names_digest(names) or int(m.group(2)) != len(names):
        if listed_bad:
            out.append(f'{len(names)} .java files under tests/ (names digest {names_digest(names)}), judged for {m.group(2)} '
                       f'(digest {m.group(3)}); judged-corpus.txt does not list them')
        else:
            added = sorted(set(names) - set(listed_names))
            removed = sorted(set(listed_names) - set(names))
            if added:
                out.append(f'{len(added)} .java files the judged corpus has not: ' + ', '.join(added[:5]) + (' ...' if len(added) > 5 else ''))
            if removed:
                out.append(f'{len(removed)} .java files of the judged corpus missing: ' + ', '.join(removed[:5]) + (' ...' if len(removed) > 5 else ''))
    return out


def input_digest(text):
    """An input's bytes as judged.tsv's last column binds them."""
    return hashlib.sha1(text.encode('utf-8', 'surrogateescape')).hexdigest()[:16]


def binding_faults(rows, inputs):
    """What leaves judged.tsv's rows ({key: the digest its row binds, '' for none}) apart from the inputs generated
    now ([(key, file name, text)]): a row of other bytes, a row binding none, a row with no input, an input with no
    row. Each a fault's words, none where every row is its input's."""
    out = []
    texts = {k: t for k, _, t in inputs}
    for k, d in rows.items():
        if k not in texts:
            out.append(f'{k}: a row with no input of corpus.py')
        elif not d:
            out.append(f'{k}: a row binding no input digest')
        elif d != input_digest(texts[k]):
            out.append(f'{k}: the row was judged for other bytes ({d}, the input now {input_digest(texts[k])})')
    out += [f'{k}: an input with no row' for k in texts if k not in rows]
    return out


def self_test():
    """Planted corpora and planted rows, judged as planted. The count of them."""
    inputs = [('cut:A.java:1', 'A.java', 'class A'), ('broken:B.java', 'B.java', 'class B {')]
    rows = {k: input_digest(t) for k, _, t in inputs}
    assert binding_faults(rows, inputs) == []
    stale = [
        ({**rows, 'cut:A.java:1': input_digest('class A {}')}, inputs, 'cut:A.java:1: the row was judged for other bytes'),
        ({**rows, 'cut:A.java:1': ''}, inputs, 'cut:A.java:1: a row binding no input digest'),
        ({**rows, 'drop:A.java:3:{': rows['cut:A.java:1']}, inputs, 'drop:A.java:3:{: a row with no input of corpus.py'),
        (rows, inputs + [('double:A.java:0:(', 'A.java', '(class A')], 'double:A.java:0:(: an input with no row'),
    ]
    for r, i, want in stale:
        f = binding_faults(r, i)
        assert len(f) == 1 and f[0].startswith(want), (want, f)
    names = ['tests/neg/a/A.java', 'tests/pos/B.java', 'tests/run/C.java']
    head = corpus_line('c0ffee', names)
    assert corpus_faults(head + '\n', names, 'c0ffee', names) == []
    planted = [
        (names + ['tests/neg/i11616/A.java'], 'c0ffee', '1 .java files the judged corpus has not: tests/neg/i11616/A.java'),
        (names[1:], 'c0ffee', '1 .java files of the judged corpus missing: tests/neg/a/A.java'),
        (names, 'beef', 'the tag checkout is at beef, judged at c0ffee'),
    ]
    for got_names, commit, want in planted:
        f = corpus_faults(head + '\n', names, commit, got_names)
        assert want in f, (want, f)
    assert corpus_faults('# head\n', names, 'c0ffee', names) == ['judged.tsv names no corpus it was judged for (judge.py writes it again)']
    assert any('does not list them' in x for x in corpus_faults(head + '\n', names[:1], 'c0ffee', names + ['tests/x/D.java']))
    # judged-corpus.txt corrupted while the checkout's names are the judged ones: each a fault on its own.
    corrupted = [
        (names + names[:1], 'lists 1 names twice'),
        (None, 'judged-corpus.txt is missing'),
        ([], 'judged-corpus.txt lists 0 names, the header 3'),
        ([names[1], names[0], names[2]], 'judged-corpus.txt is not in sorted order'),
        (names[:2], 'judged-corpus.txt lists 2 names, the header 3'),
        (names[:2] + ['tests/run/Z.java'], "judged-corpus.txt's names digest"),
    ]
    for listed, want in corrupted:
        f = corpus_faults(head + '\n', listed, 'c0ffee', names)
        assert any(want in x for x in f), (listed, want, f)
    return 1 + len(stale) + 1 + len(planted) + 2 + len(corrupted)


def generated(at):
    """(the files taken, the inputs: (key, file name, text) each, the count of broken sources among them)."""
    files = sorted(glob.glob(os.path.join(at, 'tests', '**', '*.java'), recursive=True))
    n = min(300, len(files))
    files = [files[i * len(files) // n] for i in range(n)]
    rng = random.Random(20261119)
    inputs = []
    for f in files:
        text = read(f)
        name = os.path.basename(f)
        rel = os.path.relpath(f, at).replace('/', '_')
        toks = list(TOKEN.finditer(text))
        if toks:
            k = max(1, len(toks) // 8)
            for i in range(k - 1, len(toks), k):
                inputs.append((f'cut:{rel}:{i + 1}', name, text[:toks[i].end()]))
        spots = [(m.start(), d) for d in DELIMS for m in re.finditer(re.escape(d), text)]
        for start, d in rng.sample(spots, min(8, len(spots))):
            if rng.random() < 0.5:
                inputs.append((f'drop:{rel}:{start}:{d}', name, text[:start] + text[start + len(d):]))
            else:
                inputs.append((f'double:{rel}:{start}:{d}', name, text[:start] + d + text[start:]))
    for f in sorted(glob.glob(os.path.join(BROKEN, '**', '*.java'), recursive=True)):
        inputs.append((f'broken:{os.path.relpath(f, BROKEN)}', os.path.basename(f), read(f)))
    inputs.append(('broken:large/J.java', 'J.java', '/*' + 'x' * (5 << 20) + '*/public class J {}'))
    return files, inputs, sum(1 for k, _, _ in inputs if k.startswith('broken:'))


def workdir(out, key):
    return os.path.join(out, 'w', re.sub(r'[^\w.-]', '_', key))


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        n = self_test()
        print(f'corpus: self-test: {n} of {n} planted corpora and rows judged as planted')
