# The resolved annotations' evidence harness

Part (1) of the resolved annotations' programme: the evidence the later parts are held to, tests only. Each cell is
a program with scalac 3.8.4's own verdict recorded on the JVM and on JavaScript, and this compiler's legs at one and
eight workers on each target (`teq-jvm-1`, `teq-jvm-8`, `teq-js-1`, `teq-js-8`).
- A leg's record is its status (`ok`, `refused`) and every diagnostic in the order printed: its level, file, line,
  column (the caret's one-based start) and message lines whole.
  - scalac's diagnostics are read by the typing harness's reader of its boxes;
  - this compiler's are read from its own `--diagnostics` records by the reporter contract's reader.
- scalac's message codes (`[E007]`) are no part of a leg, since this compiler prints none. They are one cell apart,
  `error-codes`, listed.
- A leg that is `ok` with no diagnostic says only that BOTH COMPILERS ACCEPT the program. It observes no run and no
  product. The programme's step (4), serialisation, loading and reflection with products both ways and their
  clients RUN, gives those cases an observation of what was made.

A run is ABNORMAL, is never recorded (--record refuses it) and never matches scalac's record, when:
- it ends with an exit status other than 0 and 1;
- it reaches its bound or panics;
- it refuses and no diagnostic can be read from it (an empty observation).

So an exit status is never taken for a verdict, and a compiler that reports nothing cannot pass a refusal's cell.
Before any leg is judged, every --check refuses:
- a pending row holding an abnormal run;
- an expected row of this compiler's legs that is not its target's scalac row;
- an empty case set or leg set.
The self-test plants each of these, and another message, file or column at a diagnostic's line.

The cells, in order:
1. The design read's 51-program journal (cases a01-a51), each with scalac's verdict on both targets. Most hold one
   wrong answer of this compiler's today:
   - an annotation argument never typed (a01, a02);
   - a missing annotation class (a14);
   - a constructor parameter's compileTimeOnly target (a19);
   - a renamed or aliased annotation (a08, a09, a11, a43, a44);
   - a user's own annotation taken for the library's by its name (a07, a10, a13).
2. To come, as the programme's order needs them:
   - the three wrong implementations' counterchecks (annotations populated on a lookup miss; resolved in the
     reader's environment; loaded annotations by simple name);
   - products in both directions with their clients RUN;
   - a resident edit;
   - the exported names' family's cells (Scala.js's verdicts).

A leg differing from scalac's record is listed in pending.txt under its case's reason in cases.tsv (one reason a
case; a word written beside it is refused). `--update` takes out the legs that match scalac now.

Run: `TEQ=<binary> tests/support/resolved-annotations.sh --check` (`--record` writes expected.tsv and pending.txt
from scalac's runs and this compiler's).
