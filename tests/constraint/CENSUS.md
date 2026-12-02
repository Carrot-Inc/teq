# The constraint programme's measurement census (master 1338326ca)

Every number below is read by `census/census_md.py` from the files of `census/master/`, each written by the command named beside it. No number here is a port's: these are master's, the baseline the programme's units are held to.

## The gate's five instruction programs: master against itself

`bench/instr-compare.sh`'s protocol (tests/gate.sh names the five programs), one side a command because the whole does not fit six minutes: `census/instr-side.sh <binary> <program> <log>` (one plain warming check at one worker, then cachegrind's instruction references of one check, a jar cache per binary and program). Master's binary built in the measuring worktree (`teq 0.1.11 1338326cab`), measured twice (A, B); the read's master count beside them.

| program | master A | master B | B against A | the read's master | A against the read's |
|---|---:|---:|---:|---:|---:|
| depth_1 | 299,876,477 | 299,876,477 | +0.0000% | 299,607,363 | +0.0898% |
| gview_1 | 605,881,990 | 605,881,893 | -0.0000% | 605,714,064 | +0.0277% |
| core-only | 2,467,055,660 | 2,467,055,222 | -0.0000% | 2,466,127,435 | +0.0376% |
| realistic-api | 5,795,740,318 | 5,795,738,935 | -0.0000% | 5,801,713,327 | -0.1030% |
| realistic-frontend | 12,227,236,823 | 12,227,235,766 | -0.0000% | 12,286,974,945 | -0.4862% |

Each side's seconds and exit: depth_1 masterA 3 s exit 0; depth_1 masterB 3 s exit 0; gview_1 masterA 7 s exit 0; gview_1 masterB 6 s exit 0; core-only masterA 21 s exit 0; core-only masterB 25 s exit 0; realistic-api masterA 47 s exit 0; realistic-api masterB 47 s exit 0; realistic-frontend masterA 93 s exit 0; realistic-frontend masterB 90 s exit 0.

## The subtype-to-bound-addition calls (core-only, callgrind)

`valgrind --tool=callgrind` over one check of core-only at one worker (the jar cache warmed), read by `census/callgrind_calls.py <profile>`: every call from `Worker::is_sub` (its recursion suffixes included) into `add_lower` and `add_upper`. The read counted 46,003 (22,437 + 8,977 + 14,589); the same reader gives 46,003 on the read's own profile.

```
<teq::typer::Worker>::is_sub -> <teq::typer::Worker>::add_lower: 22437
<teq::typer::Worker>::is_sub'2 -> <teq::typer::Worker>::add_lower: 8977
<teq::typer::Worker>::is_sub'2 -> <teq::typer::Worker>::add_upper: 14589
total subtype-to-bound-addition calls: 46003
```

0.5% of core-only's 2,467,055,660 instructions over 46,003 counted calls is 268.1 instructions per call: the programme's allowance (section 3(iii)), dotty's own short circuits priced in by the two counts below.

## The counters (a probe, never landed)

The counters are a patch kept in the tree as the census's own tool, `tests/constraint/census/counters.patch`: process-wide atomics in a module of their own (the trail's frozen depth a thread-local), printed on stderr at exit with `TEQ_CONSTRAINT_COUNTERS=1`; unset, one relaxed load. It is measuring code and never lands. `tests/constraint/census/probe.sh <a new dir>` makes a worktree of the checkout's HEAD, applies the patch (failing aloud, with git's message, where it no longer applies) and builds the probe; `tests/constraint/census/counters.sh <probe teq> <out dir>` then checks each input once at one worker, writes its counters and its call sites, and classes the sites by `ledger/state-calls.tsv` (`census/sites.py`, a probe's line taken back to the checkout's through the patch's hunks).

What each counts: `vars` every variable made (`fresh_var`); `bounds` every call of `add_upper` and `add_lower` (a variable's lower bound that is a variable delegates to `add_upper`, counted once there); `ordering links` the bounds that are variables; `snapshots`, `rollbacks` the call lines of `snapshot` and `rollback` (`rollback_to` counts every undo, `rollback`'s included); `set_asides`, `restores` the attempts' (state.rs); `largest trail` the trail's length at its deepest snapshot or undo; `gadt entries` every GADT fact pushed; and the two pricing counts: `right-var comparisons` every comparison with a variable on the right (dotty's `compareTypeParamRef` on the right, TC 628-640), those under `frozen_sub` apart (dotty short-circuits a frozen state; teq has no `assumedTrue`, so none is short-circuited by it), and `unions met with an open variable` every union on the right met with a variable on either side, those whose first success changed the constraint apart (where dotty's `either` tries the second alternative, TC 2053).

| input | exit | seconds | counters |
|---|---|---:|---|
| depth_1 | 0 | 0 | vars 0; bounds 0 (upper 0, lower 0); ordering links 0; snapshots 0; rollbacks 0; rollback_to 0; set_asides 0; restores 0; largest trail 0; gadt entries 0; right-var comparisons 0 (under frozen_sub 0, outside 0; assumedTrue: none in teq); unions met with an open variable 0 (the first success changed the constraint 0) |
| gview_1 | 0 | 0 | vars 20003; bounds 20006 (upper 4, lower 20002); ordering links 2; snapshots 60017; rollbacks 4; rollback_to 4; set_asides 0; restores 0; largest trail 40012; gadt entries 0; right-var comparisons 20007 (under frozen_sub 0, outside 20007; assumedTrue: none in teq); unions met with an open variable 0 (the first success changed the constraint 0) |
| core-only | 0 | 1 | vars 30296; bounds 48247 (upper 14589, lower 33658); ordering links 1124; snapshots 162724; rollbacks 40417; rollback_to 41539; set_asides 52; restores 0; largest trail 63961; gadt entries 0; right-var comparisons 38151 (under frozen_sub 0, outside 38151; assumedTrue: none in teq); unions met with an open variable 0 (the first success changed the constraint 0) |
| realistic-api | 0 | 1 | vars 178385; bounds 334439 (upper 158686, lower 175753); ordering links 29890; snapshots 383025; rollbacks 238402; rollback_to 238552; set_asides 1867; restores 1843; largest trail 333534; gadt entries 0; right-var comparisons 210661 (under frozen_sub 0, outside 210661; assumedTrue: none in teq); unions met with an open variable 2 (the first success changed the constraint 2) |
| realistic-frontend | 0 | 2 | vars 156605; bounds 274600 (upper 128700, lower 145900); ordering links 10856; snapshots 521264; rollbacks 187791; rollback_to 577153; set_asides 1051; restores 1033; largest trail 196095; gadt entries 1; right-var comparisons 166561 (under frozen_sub 0, outside 166561; assumedTrue: none in teq); unions met with an open variable 567 (the first success changed the constraint 567) |
| giv_4 | 0 | 0 | vars 68; bounds 68 (upper 32, lower 36); ordering links 0; snapshots 60070; rollbacks 40053; rollback_to 40053; set_asides 0; restores 0; largest trail 118; gadt entries 0; right-var comparisons 44 (under frozen_sub 0, outside 44; assumedTrue: none in teq); unions met with an open variable 0 (the first success changed the constraint 0) |
| gcx_64 | 0 | 0 | vars 19970; bounds 19972 (upper 2, lower 19970); ordering links 0; snapshots 59908; rollbacks 4; rollback_to 4; set_asides 0; restores 0; largest trail 39937; gadt entries 0; right-var comparisons 19970 (under frozen_sub 0, outside 19970; assumedTrue: none in teq); unions met with an open variable 0 (the first success changed the constraint 0) |
| lam_16 | 0 | 0 | vars 20000; bounds 0 (upper 0, lower 0); ordering links 0; snapshots 340000; rollbacks 320000; rollback_to 320000; set_asides 0; restores 0; largest trail 19999; gadt entries 0; right-var comparisons 0 (under frozen_sub 0, outside 0; assumedTrue: none in teq); unions met with an open variable 0 (the first success changed the constraint 0) |
| given_open_variable_joins | 0 | 0 | vars 2404; bounds 2106 (upper 1271, lower 835); ordering links 488; snapshots 1055; rollbacks 549; rollback_to 629; set_asides 0; restores 0; largest trail 4046; gadt entries 0; right-var comparisons 952 (under frozen_sub 0, outside 952; assumedTrue: none in teq); unions met with an open variable 0 (the first success changed the constraint 0) |
| singleton_union_wide | 0 | 0 | vars 0; bounds 0 (upper 0, lower 0); ordering links 0; snapshots 749; rollbacks 624; rollback_to 2732; set_asides 0; restores 0; largest trail 0; gadt entries 0; right-var comparisons 0 (under frozen_sub 0, outside 0; assumedTrue: none in teq); unions met with an open variable 0 (the first success changed the constraint 0) |

The counters move no product: every tests/cases program and tests/tasty/src source checked with `--products` by master and by the probe with `TEQ_CONSTRAINT_COUNTERS=1` at one worker, the products compared byte for byte (`lean-products.sh`'s comparison; `census/master/probe-products.txt`, a line per program): noproducts 271, same 3881.

The call lines of the four state operations, by the class `ledger/classify.py` gives each line (`census/master/sites.tsv`):

| input | snapshot | rollback | set_aside | restore |
|---|---|---|---|---|
| depth_1 | - | - | - | - |
| gview_1 | alternatives 20011, probe 3, transaction 40003 | probe 4 | - | - |
| core-only | alternatives 86403, probe 12365, transaction 63956 | alternatives 2244, probe 16854, transaction 21319 | retained-attempt 52 | - |
| realistic-api | alternatives 168314, outside src/typer (src/interp/quoted.rs) 602, probe 58059, transaction 156050 | alternatives 6087, outside src/typer (src/interp/quoted.rs) 602, probe 59248, transaction 172465 | retained-attempt 1867 | retained-attempt-restored 1843 |
| realistic-frontend | alternatives 331891, outside src/typer (src/interp/quoted.rs) 1108, probe 42366, transaction 145899 | alternatives 48071, outside src/typer (src/interp/quoted.rs) 1108, probe 43702, transaction 94910 | retained-attempt 1051 | retained-attempt-restored 1033 |
| giv_4 | alternatives 20006, probe 40000, transaction 64 | probe 40000, transaction 53 | - | - |
| gcx_64 | alternatives 19968, transaction 39940 | transaction 4 | - | - |
| lam_16 | alternatives 20000, probe 320000 | probe 320000 | - | - |
| given_open_variable_joins | alternatives 376, probe 147, transaction 532 | probe 164, transaction 385 | - | - |
| singleton_union_wide | alternatives 125, probe 624 | probe 624 | - | - |

