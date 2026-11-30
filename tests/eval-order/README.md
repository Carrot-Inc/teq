# eval-order

What an application evaluates and when, and what a method reference adapts to, held to scalac 3.8.4 and Scala.js
1.22.0 on six legs. `tests/eval-order.sh` runs the table; `--record scalac` and `--record scalajs` remake an oracle's
records. The recorder and reader pin the compiler version on every record. Use `--add` to list new failures.

## The legs and their oracles

- scalac-jvm: each cell compiled alone by scalac 3.8.4, its diagnostics whole (the board's reporter), its run in a
  `java` process of its own.
- scalajs: the accepted cells linked into one program by Scala.js 1.22.0 in its development mode, run once per cell
  by `node`.
- teq's `js` and `js-std` are held to the scalajs record; its `interp` and `jvm` to the scalac-jvm record. Where the
  two oracles disagree (an interpolation's or a `+` chain's order: scalac's JVM evaluates every operand before
  rendering, Scala.js renders each as its `+` runs), each leg is held to its own platform's.

## What a cell records

Each cell prints numbered effect events, each label's count and its final state. A cell that catches a throw
reports the event after which it surfaced. The table observes compilation and execution separately. It records
exit status, signal, timeout and panic for each stage, missing artifacts, every error and warning (severity,
file name, line, column and every message line), and the run's complete stdout and stderr lines.

An emitted JavaScript file carries one more observation, `std`. The class declaration
`class scala$collection$immutable$ArraySeq$ofInt extends ` identifies `scala-library`. Its absence identifies
`lean`. Each JS leg must emit the std its command requested. A successful JVM build must produce a jar.

A line in `tests/pending/eval-order.txt` holds the first difference for the reader, then
`[oracle <12>] [teq <12>]`. The hashes are the first 12 hexadecimal characters of SHA-256 over the oracle
record file and the normalized teq observation respectively. The observation is UTF-8 JSON with sorted keys
and compact separators. The suite checks the whole line, so even a change after the first difference is visible.

## Comparing emitted JavaScript

The gate compares `inorder` with its positional twin `posargs` on both JS legs. Each pair must emit equal
byte lengths and equal counts of literal `let ` bindings in the same run.

`tests/eval-order.sh --bytes <base teq> <head teq>` builds both JS legs of every cell with both binaries.
It prints base and head bytes, their difference and the change in literal `let ` count, then sums each column.
A dash means that build emitted no JavaScript and contributes zero to the sum. All products are temporary.

## What it does not judge

- WARNINGS where both scalac and teq accept a cell: the table's claim is the order of effects, the values and the
  acceptance. A refusal's diagnostics are judged whole.
- AN EXCEPTION's CLASS AND MESSAGE where they depend on a platform setting: a null dereference is an
  UndefinedBehaviorError under Scala.js's development linker and a JavaScriptException under its release linker, and
  its message on the JVM is the JDK's. Those cells catch the throw themselves and print `threw`: they are held to the
  throw and to the events before it.

## Fail closed

The self-test counts each plant kind and requires every kind to run.

- The record reader rejects missing, malformed, duplicate and unknown records, a failed oracle process,
  a refusal without an error, an acceptance with an error and a changed compiler version.
- The judge distinguishes a timeout, a compiled and caught throw against an oracle refusal, changed counts
  and a wrong value. A panic on each of js-std, jvm and interp must turn that leg red. A listed wrong value
  must turn red again if the leg panics or the oracle record changes.
- Compiler wrappers change a listed acceptance's run to exit 3 and a listed stdout mismatch's later lines.
  Each must break the listing. Other wrappers add an error to a successful compile, exit 1 without an error,
  drop the JS std option or drop the JVM target. Each must produce its own observed failure.
- Appending one newline to the JavaScript for `named@js` must preserve its passing verdict.
