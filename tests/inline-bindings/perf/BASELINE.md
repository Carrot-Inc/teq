# The inline expansion's cost on master: the baselines of perf/gen.py's programs

Measured by `tests/inline-bindings/perf/baseline.sh <probe> <dir>` with a probe binary: master's release of
22077bcd5c with the counters patch of the inline expansion's bindings applied (`TEQ_TEST_INLINE_COUNTERS`; the
patch is not in the tree, and with its variable unset the probe's products are master's). On a machine of sixteen
CPUs whose host ran at a load of 74 to 84 (2 Dec). Each program is built to JavaScript (`teq compiler build <program>
-o x.js`).
The counters are perf/gen.py's README's (tree, type and class visits, drop rounds and their nodes, the type store's
types at the end); the seconds the best of three; the bytes the JavaScript's. Every program's run prints its
checksum and `receivers 64`, where scalac's prints `receivers 0` (the receiver table's question, perf/gen.py).

## By the substitution walk, one worker

| program | expansions | copied | walked | walked, most | type visits | type visits, most | class copies | class settles | drop rounds | drop nodes | drop nodes, most | store types | seconds | bytes | the run |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| depth_8 | 513 | 2368 | 2368 | 5 | 1408 | 3 | 0 | 0 | 0 | 0 | 0 | 893 | 0.022 | 14077 | `depth_8 checksum 920494 receivers 64` |
| depth_16 | 1025 | 4928 | 4928 | 5 | 2944 | 3 | 0 | 0 | 0 | 0 | 0 | 893 | 0.023 | 14279 | `depth_16 checksum 188559 receivers 64` |
| depth_32 | 2049 | 10048 | 10048 | 5 | 6016 | 3 | 0 | 0 | 0 | 0 | 0 | 893 | 0.026 | 14551 | `depth_32 checksum 724695 receivers 64` |
| dup_8 | 193 | 1280 | 1280 | 15 | 896 | 8 | 0 | 0 | 0 | 0 | 0 | 1021 | 0.022 | 14140 | `dup_8 checksum 920494 receivers 64` |
| dup_16 | 193 | 2304 | 2304 | 31 | 1408 | 16 | 0 | 0 | 0 | 0 | 0 | 1021 | 0.023 | 14628 | `dup_16 checksum 188559 receivers 64` |
| dup_32 | 193 | 4352 | 4352 | 63 | 2432 | 32 | 0 | 0 | 0 | 0 | 0 | 1021 | 0.025 | 15220 | `dup_32 checksum 724695 receivers 64` |
| unused_8 | 513 | 1856 | 1856 | 4 | 1792 | 4 | 0 | 0 | 512 | 1600 | 4 | 1406 | 0.022 | 16266 | `unused_8 checksum 924654 receivers 64` |
| unused_16 | 1025 | 3904 | 3904 | 4 | 3840 | 4 | 0 | 0 | 1024 | 3136 | 4 | 1918 | 0.026 | 16267 | `unused_16 checksum 924654 receivers 64` |
| unused_32 | 2049 | 8000 | 8000 | 4 | 7936 | 4 | 0 | 0 | 2048 | 6208 | 4 | 2942 | 0.026 | 16267 | `unused_32 checksum 924654 receivers 64` |
| typeonly_1 | 65 | 192 | 192 | 3 | 64 | 1 | 0 | 0 | 0 | 0 | 0 | 958 | 0.022 | 22300 | `typeonly_1 checksum 163594 receivers 64` |
| typeonly_8 | 65 | 640 | 640 | 10 | 512 | 8 | 0 | 0 | 0 | 0 | 0 | 1406 | 0.022 | 17503 | `typeonly_8 checksum 163594 receivers 64` |
| typeonly_64 | 65 | 4224 | 4224 | 66 | 4096 | 64 | 0 | 0 | 0 | 0 | 0 | 4990 | 0.025 | 18678 | `typeonly_64 checksum 163594 receivers 64` |
| kept_1 | 65 | 128 | 128 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 895 | 0.022 | 16301 | `kept_1 checksum 163594 receivers 64` |
| kept_4 | 65 | 128 | 128 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 898 | 0.021 | 16301 | `kept_4 checksum 163594 receivers 64` |
| kept_16 | 65 | 128 | 128 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 910 | 0.022 | 16302 | `kept_16 checksum 163594 receivers 64` |

## At eight workers, and by the copy measurement

At eight workers every counter of an expansion is the one worker's; the type store's count at the end differs by
the workers' own types (each program's two figures below). By the copy measurement (`TEQ_INLINE_MEASURE=copy`:
copied as the walk would copy it, then retyped) the walk's figures move to the retype path's:

| program | store types @1 / @8 | seconds @8 | copy: retyped | copy: retyped, most | copy: type visits | copy: store types | copy: seconds |
|---|---|---|---|---|---|---|---|
| depth_8 | 893 / 831 | 0.026 | 1986 | 5 | 448 | 893 | 0.024 |
| depth_16 | 893 / 831 | 0.027 | 4034 | 5 | 960 | 893 | 0.025 |
| depth_32 | 893 / 831 | 0.031 | 8130 | 5 | 1984 | 893 | 0.027 |
| dup_8 | 1021 / 959 | 0.031 | 1794 | 24 | 768 | 1021 | 0.021 |
| dup_16 | 1021 / 959 | 0.027 | 3330 | 48 | 1280 | 1021 | 0.023 |
| dup_32 | 1021 / 959 | 0.029 | 6402 | 96 | 2304 | 1021 | 0.025 |
| unused_8 | 1406 / 1345 | 0.025 | 1986 | 5 | 1344 | 1918 | 0.023 |
| unused_16 | 1918 / 1857 | 0.028 | 4034 | 5 | 2880 | 2942 | 0.026 |
| unused_32 | 2942 / 2881 | 0.029 | 8130 | 5 | 5952 | 4990 | 0.03 |
| typeonly_1 | 958 / 897 | 0.026 | 258 | 4 | 64 | 958 | 0.022 |
| typeonly_8 | 1406 / 1345 | 0.027 | 706 | 11 | 512 | 1406 | 0.023 |
| typeonly_64 | 4990 / 4929 | 0.029 | 4290 | 67 | 4096 | 4990 | 0.027 |
| kept_1 | 895 / 834 | 0.024 | 386 | 6 | 0 | 959 | 0.021 |
| kept_4 | 898 / 837 | 0.025 | 962 | 15 | 0 | 1154 | 0.022 |
| kept_16 | 910 / 849 | 0.026 | 3266 | 51 | 0 | 1934 | 0.027 |

## The counters' controls

Each counter the table reads zero for was made non-zero on a program of its own by the same probe (2 Dec), so that
a zero above is the program's and not a dead hook's: `class_copies 1` and `class_settles 1` on an object's inline
method whose body makes a local class reading `O.this` and instantiates it (`{ class C { def get = O.this.n }; new
C().get }`, called through `receiver()`), on JavaScript and on the JVM; `drop_rounds` and `drop_nodes` above zero on
unused_N (above). With the variable set the probe's JavaScript is byte for byte master's on depth_32, dup_32,
unused_32, typeonly_64 and kept_16 at one and at eight workers, and on the control at one worker on JavaScript and the
JVM: the counters move no product.

## What the figures say, and what is not measured

- depth_N: N nested expansions a site, 64 sites: the walk's nodes grow linearly (2,368, 4,928, 10,048), at most 5
  an expansion. No drop round runs on these programs on master, so the read's count over each level's whole subtree
  (d(d+1)/2) is not observed here.
- dup_N: one expansion copied N times as an inline argument: the most one expansion walks grows with N (15, 31, 63).
- unused_N: a drop round an expansion with a binding (512, 1,024, 2,048), at most 4 nodes each.
- typeonly_K: O.this in types alone: type visits grow with K (64, 512, 4,096), and so does the type store.
- kept_K: the walk copies no class (0 here, 1 on the control whose class is instantiated), and the output's bytes do
  not grow with K; whether master keeps none of the never-instantiated classes dotty keeps (computeThisBindings, the
  ladder's L2) is read from those two figures, not from a tree.
- Not measured here: allocations and retained memory beyond the type store's count; instructions; a library's
  body read from its products or a jar against its source; the JVM and the interpreter; a watch session's rebuild.
  The seconds are a build's whole (tens of milliseconds) at a loaded host: the counters are the baselines, the
  seconds only their order.
