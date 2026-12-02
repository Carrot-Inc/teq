"""units_md.py <out dir> <teq checkout>: writes <out dir>/units.md from the computed tables (units.tsv, node-units.tsv,
rows-units.tsv, sccs.tsv, boundaries.tsv, the log of run.sh) and the tables read by hand beside this script
(rust-map.tsv, rows.tsv). Every count in it is read from those files here."""
import collections
import csv
import os
import re
import subprocess
import sys

d, teq = sys.argv[1], sys.argv[2]
here = os.path.dirname(os.path.abspath(__file__))


def tsv(path):
    return list(csv.DictReader((l for l in open(path) if not l.startswith("#")), delimiter="\t"))


units = tsv(os.path.join(d, "units.tsv"))
nodeu = tsv(os.path.join(d, "node-units.tsv"))
rowsu = tsv(os.path.join(d, "rows-units.tsv"))
rows = tsv(os.path.join(here, "rows.tsv"))
rust = {r["row"]: r["teq today (file:line at 1338326ca)"] for r in tsv(os.path.join(here, "rust-map.tsv"))}
edges = tsv(os.path.join(d, "edges.tsv"))
nodes = tsv(os.path.join(d, "nodes.tsv"))
sccs = tsv(os.path.join(d, "sccs.tsv"))
bounds = tsv(os.path.join(d, "boundaries.tsv"))
amb = tsv(os.path.join(d, "ambiguous.tsv"))
log = open(os.path.join(d, "units.log")).read() if os.path.exists(os.path.join(d, "units.log")) else ""
unit_of = {r["node"]: r["unit"] for r in nodeu}
u1 = next(u for u in units if u["unit"] == "U1")
kinds = collections.Counter(e["kind"] for e in edges)
largest = sorted((int(c["size"]) for c in sccs), reverse=True)


def typer_files():
    """The tree's src/typer files: git's listing where the tree is a checkout, else the files themselves (a tree taken
    out by `git archive` holds the tracked files alone)."""
    r = subprocess.run(["git", "-C", teq, "ls-files", "--", "src/typer"], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        return sorted(l for l in r.stdout.split("\n") if l.endswith(".rs"))
    root = os.path.join(teq, "src/typer")
    return sorted(os.path.relpath(os.path.join(dp, f), teq) for dp, _, fs in os.walk(root) for f in fs if f.endswith(".rs"))


TYPER = typer_files()


def call_lines(pattern):
    out = []
    for f in TYPER:
        for i, line in enumerate(open(os.path.join(teq, f), encoding="utf-8"), 1):
            if pattern in line:
                out.append(f"{f}:{i}")
    if not out:
        sys.exit(f"units_md: no line of {teq}'s src/typer holds {pattern!r}: the tree's typer was not read")
    return out


same = call_lines(".is_same(")
same_type = call_lines(".is_same_type(")
o = []
w = o.append
w("# Landing units of dotty 3.8.4's constraint handling (computed)")
w("")
w(f"`run.sh` computes everything below from dotty's sources at the tag 3.8.4 (RULES.md states each rule). The universe: "
  f"{len(nodes)} definitions; {len(edges)} edges (`edges.tsv`: caller, callee, the caller's file and line, the kind, "
  f"how it was resolved); the closure: {sum(1 for _ in nodeu)} definitions; {len(sccs)} strongly connected "
  f"components (largest {largest[:4]}); {len(units)} landing units. Edge kinds: "
  + ", ".join(f"{k} {v}" for k, v in kinds.most_common()) + ". The by-reading resolutions are the "
  f"`read` edges ({kinds['read']}, `resolve.tsv` with each reason); dispatch is marked "
  f"(`dispatch-override` {kinds['dispatch-override']}, `dispatch-abstract` {kinds['dispatch-abstract']}), and "
  f"so are overloads told apart by arity (`-overload`) and receivers typed at their binding (`-typed`). "
  f"{len(amb)} references stay ambiguous (`ambiguous.tsv`); none has a candidate reaching a touching definition, so "
  f"none can change the closure (run.sh fails otherwise).")
w("")
w("## The finding: one unit holds the core")
w("")
w(f"U1 holds {u1['size']} of the closure's definitions: {u1['files']}. Its strongly connected core is "
  f"{largest[0]} definitions (the comparer, ConstraintHandling's insertion and ordering, OrderingConstraint's "
  "`validBoundFor`/`replace`, TyperState's commit and merge, the GADT state's bounds, TypeVar's instantiation, "
  "isFullyDefined and instDecision, the prototypes' `constrained`, `normalize` and `isMatchedBy`, match type "
  "reduction); M1 (the handling's and the comparer's state), M2 (the store classes) and M3 (cycles of units) bring "
  "the rest. The cycles are dotty's own, each a path of edges with its lines (`explain.py <dir> <node>` prints the "
  "shortest one each way; each step below is written with the line of its call), for instance:")
w("")
w("- `OrderingConstraint.replace` (OC 678) -> `replaceParamIn` 743 -> `validBoundsFor` 711 -> `validBoundFor` 582 -> "
  "`lub` (OC 551) -> TC `lub` 3501 -> `mergedLub` 2614 -> `isSubType` 2581 -> `recur` 226; and back: `recur` -> "
  "`firstTry` 1632 -> `secondTry` 359 -> `compareTypeParamRef` 466 -> `addConstraint` (TC 463) -> `addParamBound` "
  "(CH 888) -> `addLess` 866 -> `unify` 408 -> `replace` (CH 467).")
w("- `TyperState.commit` (TS 163) -> `mergeConstraintWith` 189 -> `addToConstraint` (TS 238) -> CH `addOneBound` 800 -> "
  "`isSub` (CH 350) -> `isSubType` -> `recur`; and back: `recur` -> `firstTry` -> `isMatchedByProto` 356 -> "
  "`SelectionProto.isMatchedBy` (TC 2352) -> `qualifies` 270 -> `normalizedCompatible` 267 -> `commit` (PT 74).")
w("")
w("THE CUT ANALYSIS (data for a question, no split made here): the core's largest component left once a named group "
  "of definitions is taken out, from `units.py`'s output:")
w("")
for line in log.splitlines():
    if line.strip().startswith(("cut ", "all four")):
        w(f"- {line.strip()}")
w("")
w("So no group of the four separates the comparer from the insertion: ConstraintHandling's insertion asks the "
  "relation (`isSub` for satisfiability, CH 350; `legalBound`'s polarity, CH 277-295; the joins and meets of "
  "`addOneBound`, CH 322-333) and the relation inserts (`addConstraint` from the parameter arms, TC 463, 645).")
w("")
w("## U1's landing: what is prepared ahead and what is the switch (landing.tsv)")
w("")
w("U1 lands whole: what can be prepared lands ahead as parts that change no behaviour, each "
  "proved by equality with master, and the switch of the core cycle is one landing with the suite's cells. "
  "`landing.py` places each of U1's definitions by the map's facts alone (its docstring gives the rules): its position "
  "against the core cycle (`cycle`, `reaches` it from outside, `below` it), the store class it belongs to, and the "
  "programme rows its lines fall in with teq's implementation of each (rust-map.tsv). An abstract declaration takes its "
  "implementations' position. A position is no claim of equality: a definition lands ahead only with its equality "
  "proof, and `ahead by position` lands ahead only where teq has a counterpart for it to replace; where teq has none it "
  "lands with its first caller. The status of each definition's counterpart (the same fact; another form, named; "
  "absent) is owed per definition, in the same form as the boundary rows'.")
w("")
landing_log = open(os.path.join(d, "landing.log")).read() if os.path.exists(os.path.join(d, "landing.log")) else ""
for line in landing_log.splitlines():
    w(f"- {line.strip()}")
w("")
w("The controls the programme names: `TyperState.commit` and `TyperState.mergeConstraintWith` are in the cycle and land "
  "`interface ahead` (the typer state's commit and merge as an interface, their merge's semantics at the switch), as "
  "does `Contexts.withFreshTyperState`; the constraint's representation (`Constraint`, `OrderingConstraint`, "
  "`GadtConstraint`) is `ahead by position` except where its definitions reach the cycle (`OrderingConstraint.replace` "
  "through `validBoundsFor`'s `lub`, among others), which land `interface ahead`.")
w("")
w("## The read's stage table against the graph")
w("")
w("Each forward dependency the read's finding 1 names is an edge here (rows-units.tsv and edges.tsv hold the lines):")
w("")
w("| read's stage dependency | the edges at the tag | where the graph differs |")
w("|---|---|---|")
w("| C1 -> C4: `legalBound`'s polarity in necessary mode, CH 277-295 | `legalBound` -> `necessaryConstraintsOnly` (CH 282, 292) | the same; both in U1 |")
w("| C1 -> C4: `addOneBound`'s joins and meets, CH 322-333 | `addOneBound` -> `Type.&`, `Type.|` (CH 329, 330) -> `glb`/`lub` | the same; both in U1 |")
w("| C1 -> C4: OC `validBoundFor` calls `lub`, 543-558 | `validBoundFor.recur` -> `lub` (OC 551) | the same; the store's `replace` reaches it too (above) |")
w("| C1 -> C3: satisfiability, CH 350-353 | `addOneBound` -> `isSub` (CH 350) | the same |")
w("| C1 -> C5: compared lambdas, CH 843-860 | `avoidLambdaParams` reads `comparedTypeLambdas` (CH 844-858) | a shared variable, not a call: M1 lands it with `comparingTypeLambdas` (TC 212) |")
w("| C1 -> C2: frozen containment in `TypeBounds.&`, Types 5750-5769 | `TypeBounds.&` -> `frozen_<:<` (Types 5760-5768) | the same |")
w("| C2: a flag cannot govern C3's writers | `inFrozenConstraint` writes `frozenConstraint`, `caseLambda`; `canConstrain` reads them (CH 482-495, 811-819) | M1 lands them together in U1 |")
w("| C2 -> C6: equality's rollback restores GADT, TC 2188-2193 | `rollbackConstraintsUnless` -> `rollbackGadtUnless` (TC 2191) | the same |")
w("| C3 -> C6: applied GADT bounds, TC 1351-1365, 1515-1520 | `byGadtBounds`, `byGadtOrdering` -> `gadt.contains`, `isLess` (TC 1358-1360, 1517-1519) | the same |")
w("| C4 -> C6: `necessaryEither` restores both, TC 2115-2147 | `necessaryEither` -> `gadtState.restore` (TC 2127-2144) | the same |")
w("| C5: lands separately once its contracts exist | `isSubArgs` (TC 1807) in the core component | differs: the arguments' recursion is in the core cycle |")
w("| C6: no later stage needed | the GADT state's members (M2) and its bounds in the core | differs: GadtConstraint's `fullBounds`, `addBound`, `isSub` are in the core cycle |")
w("| (not in the table) | `TyperState.commit` -> `mergeConstraintWith`; `isMatchedBy` -> `normalizedCompatible`; `MatchType.reduced` -> `matchCases`; `TypeOps.simplify` -> `isFullyDefined` | the graph adds these cycles through the typer state, the prototypes and match reduction |")
w("")
w("`constrainResult` (ProtoTypes 86-111) is above U1, not inside it: it calls the core and the core does not call it, "
  "so it can land after U1 (the programme's section 4 puts it in the alternatives' unit). `necessaryGadtConstraint` "
  "(TC 2175) is above U1 likewise.")
w("")
w("## The programme's rows and their units")
w("")
w("Each row's cited lines, the definitions overlapping them and their units (`rows-units.tsv`); teq's implementations "
  "today; the deleting commit. The cells are `tests/constraint/` cases carrying the row (`cases.tsv`'s `rows` column).")
w("")
w("| row | units of its definitions | teq today (1338326ca) | deleting commit |")
w("|---|---|---|---|")
for r in rows:
    got = collections.Counter(x["unit"] for x in rowsu if x["row"] == r["row"])
    us = ", ".join(f"{u} x{c}" for u, c in got.most_common())
    dele = "the commit landing U1" if "U1" in got else "the commit landing its unit"
    if r["row"] == "cc":
        dele = "none: a named boundary"
    w(f"| {r['row']} {r['label']} | {us} | {rust.get(r['row'], 'the match reducer names its own (its step0 section 7)')} | {dele} |")
w("")
owned_n = sum(1 for _ in open(os.path.join(d, "owned-outside.tsv"))) - 1
w(f"A row's definition outside the closure is owned by rule O (RULES.md; {owned_n} definitions in "
  "`owned-outside.tsv`: by its encloser's unit, else its callers'), marked `(rule O)` above; one neither enclosed nor "
  "called by the closure has no unit (`outside the closure, no owner`): the capture-checking row's tracing helpers.")
w("")
w("## The match reducer's (P) rows, owned here by definition")
w("")
for row in ("mr13", "mr14", "mr22"):
    ds = [x for x in rowsu if x["row"] == row and x["node"] != "-"]
    w(f"- {row}: " + ", ".join(f"`{x['node']}` ({x['unit']})" for x in ds) + ".")
w("")
w("Each is owned once, by its unit: the match reducer names them by these node ids and owns none.")
w("")
w("## Equality's callers: the unit consolidating equality")
w("")
w(f"Row 8 is in U1, which consolidates equality: `is_same` (src/typer/subtype.rs 764) is deleted there and its "
  f"{len(same)} call lines move to dotty's `isSameType` with its rollback; `is_same_type` (src/typer/expr.rs 7428) "
  f"and its {len(same_type)} call lines move with it.")
w("")
w(f"- `is_same` ({len(same)}): " + ", ".join(same) + ".")
w(f"- `is_same_type` ({len(same_type)}): " + ", ".join(same_type) + ".")
w("")
w("## The other units, by owner")
w("")
by_owner = collections.defaultdict(list)
for u in units:
    by_owner[u["owner"]].append(u)
for own in sorted(by_owner):
    us = by_owner[own]
    if own.startswith("the programme: the core"):
        continue
    w(f"### {own} ({len(us)} units, {sum(int(u['size']) for u in us)} definitions)")
    w("")
    for u in us:
        w(f"- {u['unit']} ({u['size']}): {u['members']}")
    w("")
w("The owners by rule O (units.py): a unit above U1 holding an entry or a definition of the programme's files is the "
  "programme's (its readers' unit: programme section 4; each lands after U1, in its own commit or several together, "
  "its deleting commit named by its unit); a unit above U1 elsewhere is a consumer outside the programme, which calls "
  "U1 through its API (the boundary contract: TypeComparer's entries, the typer state's fork, commit and "
  "snapshot, TypeVar's instance) and is a row of the consumer ledger (`tests/constraint/ledger/consumers.md`); a unit "
  "below U1 lands with or before it.")
w("")
w("## The boundaries: where the graph stops")
w("")
cls = collections.Counter()
re_entry = collections.Counter()
for b in bounds:
    for c in b["class"].split(" | "):
        cls[c] += 1
        if b["reenters"] != "-":
            re_entry[c] += 1
w(f"{len(bounds)} names resolve only outside the universe (`boundaries.tsv`: calls, contract class, the universe names "
  "its definitions name, places). The contract that replaces following each class:")
w("")
CONTRACT = {
    "the type layer": "a pure function of the type and the context: it reads the constraint only through TypeVar's "
                      "instance and the constraint's entries (the read primitives of the store contract, C0 "
                      "observation 4), never writes it; where it names a universe definition (re-entering) it "
                      "enters the relation through that definition, which is in the graph",
    "symbols and denotations": "symbol and denotation queries; a denotation's info may be computed on demand "
                               "(completion: the Namer's boundary), never writing the constraint of the asking state",
    "contexts, modes and settings": "context accessors and modes; `fresh`, `setNewTyperState`, `withTyperState` "
                                    "are the typer state's fork (C0 observations 1, 6)",
    "trees": "tree construction and traversal: no store access",
    "the typer outside the programme": "typing: runs in the context it is given, forks its own typer states "
                                       "(Typer's `tryEither`, the implicit search) and enters the relation through "
                                       "the comparer's entries; the consumer ledger's rows",
    "inlining and macros": "inlining and macro expansion: typing under the caller's typer state (the inliner's "
                           "boundary); its own constraint use goes through the comparer's entries",
    "phases": "phase transformers: after typing, no constraint",
    "reporting and printing": "messages and printers: read the constraint for display only",
    "capture checking (the named boundary)": "`makeVarState`, `subCaptures`; the frozen decision selecting a closed "
                                             "state (TC 2926 onward): a named boundary, not a unit",
    "utilities and the rest": "collections, positions, names, statistics: no store access",
}
w("| class | names | of them re-entering (one level) | contract |")
w("|---|---|---|---|")
for c, n in cls.most_common():
    w(f"| {c} | {n} | {re_entry[c]} | {CONTRACT.get(c, '')} |")
w("")
open(os.path.join(d, "units.md"), "w").write("\n".join(o) + "\n")
print(f"units.md: {len(o)} lines")
