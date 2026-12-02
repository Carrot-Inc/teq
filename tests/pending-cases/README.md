Programs scalac accepts that teq still rejects or runs otherwise, with the output scalac gives. A program scalac crashes on where teq is to report dotty's assertion as an internal error naming it holds scalac's crash as its outcome (`repr_child_prefix_assertion`).

The line `pending-cases` runs them (`./tests/run.sh --dir=tests/pending-cases`: tests/gate.sh, tests/all.sh, the
hosted group `core`): each program is built for JavaScript and run on node, its output held to its `.expected`. They
live here, not under `tests/cases/` (where a directory is run as one program), and a case moves to `tests/cases/` with
the change that makes it pass. Those teq does not pass yet are listed in tests/pending/pending-cases.txt, each bound
to what it does (tests/support/pending.py --bound):
- its kind: wrong output, refused, crashed or timed out;
- its exit;
- a digest of its whole observation: every line the build and the run printed, with the checkout's own path made
  one and, where the program threw, node's own lines of the report it ends with left out (the frames of node's
  loader and its version line, by their place in that report alone).
The digests were shown equal on node 22.23.3 and 25.9.0, and from two checkouts at different paths, for the 185
listed on 2 Dec 2026. A listed program that fails another way fails the line until `--update` binds it anew, said
program by program. A program without its `.expected` fails the line, but for those tests/support/not-runnable.txt
records by name with their reason.

`scalameta-parser/` holds programs of scalameta's parser tests (tests/fix/scalameta) that scalac's parser accepts and
teq's refuses or reads otherwise (scalac's reading in the note), one a file and each a case of its own, scalameta's tree
in its note, which teq fix's tree gives once teq types the program; a case goes with the change that makes teq's parser
read it as scalac does, and one listed in tests/fix/scalameta/LISTED.txt, a defect of teq's lexer, with its line. It
has no expected outputs yet and is recorded not runnable (tests/support/not-runnable.txt): they come with their own
part.
