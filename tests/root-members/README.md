# Root members

Run `TEQ=/absolute/path/to/teq tests/root-members/run.sh`. The four legs build JVM class files against scala-library 3.8.4, build JavaScript with each standard library, and run the interpreter. The product clients consume the original teq producer fixture from dcd33b678, a scalac product and a fresh teq product at one and eight workers.

Every mode checks Node's major before running a leg or oracle and prints the version on the first transcript line. The records were proved under Node 22 and Node 25; another major is refused by name.

The producer and client builds check the compiler's `--time` workers section, which distinguishes one worker from several. The interpreter's one- and eight-worker requests remain unverified because its timing report contains only phases.

`--sample` runs the landing gate's selection in `suite.py`, including both product clients with every producer and worker count. Both the full suite and the sample run every self-test and require a positive count for each plant kind.

## Capturing observations

`--record` uses offline Scala CLI with Scala 3.8.4 and Scala.js 1.22.0 fastLinkJS, checks their reported versions, and runs the programs with Java and Node. The linker runs on one processor. The product oracle compiles the producer and client separately. The recorder checks the source, diagnostic codes, exit status, output and ordered diagnostics against the previous capture. It permits additional trailing errors when the prior sequence is an exact prefix and all verdict kinds agree. It writes the oracle observations and calls, the scalac fixture and the list of differences after checking every leg.

A listed difference names its row and binds two digests. One identifies the oracle record. The other covers the measured candidate observation and each stage's exit status, stdout and normalised stderr in order. Both compilers' diagnostics use the board's comparison, including every error. Timing data, local paths and generated code locations are normalised. Each run keeps the commands and original output in the directory printed on its first line.

`--record-bindings` measures the candidate after checking its results against the oracles and list. Normal runs compare those measurements with `calls.json`.

All JSON fixtures and product manifests use one loader that rejects duplicate keys, including in the manifest embedded in a fixture.

## Reading the calls

Keys name the cell and leg. Product-client keys also name the producer and requested worker count. An interpreter's observable user bodies appear in program output.

- Interpreter bindings record the source line count from the timing report and check it against the supplied sources. A refusal with no phases section records `null`.
- Candidate `selections` identify the pickle, enclosing method, selected owner and signed name. The writer can leave an owner implicit or lower an operation without a corresponding selection.
- The scalac reader supplies the enclosing symbol, selected owner, method, signature, receiver, type arguments, instantiated function type, result and selection kind. These rows appear under `instantiated` for candidate executables and `selections` for oracle executables and library products. Reader refusals have their own listed entries. Each product also retains its declarations and must pass the `tasty --nodes` package check.
- JVM `instructions` record the enclosing class and method, opcode, reference kind and target where applicable. JavaScript records the enclosing body, dispatch or operator kind and target. The rows include calls to equality, hashing and class helpers from the program.
- Reflective calls record the JavaScript callee and selected name, or the JVM invoke target and nearest preceding string constant in that method.
- The `bodies` are the names of the reached member implementations in execution order, including the JVM Java parent. An instrumented run must reproduce the program's exit status and stdout.

The suite requires the cached Scala 3.8.4 compiler and library, Scala CLI, a JDK and Node 22 or 25. Recording Scala.js also requires its cached linker and libraries.
