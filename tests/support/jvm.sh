# tests/support/jvm.sh: the JVMs a shell harness starts, each through these (tests/support/jvm.py says why): with no
# performance data file and with the JVM's own logging on stderr.
#   "${JVM_JAVA[@]}" ARGS...    java with the flags (an array, so that `timeout` and `taskset` can run it);
#   "${JVM_JAVAC[@]}" ARGS...   javac with them, each as -J;
#   "${JVM_JAVAP[@]}" ARGS...   javap with them, each as -J (its output a record: the descriptors);
#   jvm_java, jvm_javac         the same as functions, where nothing wraps the call;
#   "${JVM_JAR[@]}" ARGS...     jar with them, each as -J;
#   "${JVM_SCALA_CLI_RUN[@]}"      `scala-cli run`'s options: JVM_SCALA_CLI_COMPILE's first (run compiles its sources
#                                  in a compiler JVM of its own), then the program's JVM's: --java-opt
#                                  -XX:-UsePerfData and --java-opt @jvm-log.opts, the two -Xlog options in an argument
#                                  file (scala-cli keeps only the first -Xlog of those --java-opt gives;
#                                  tests/support/jvm.py);
#   "${JVM_SCALA_CLI_COMPILE[@]}"  `scala-cli compile`'s for the compiler's JVM: --server=false (under the default
#                                  server the compiler is Bloop's JVM, which no option reaches), then --javac-opt
#                                  -J<option> each, in order.
# scala-cli's own `java -version` takes no option of its command line and is not flagged.
# The environment's JVM options are cleared on sourcing: a JVM that reads one prints it first.
JVM_FLAGS=(-XX:-UsePerfData -Xlog:disable -Xlog:all=warning:stderr)
JVM_JAVA=(java "${JVM_FLAGS[@]}")
JVM_JAVAC=(javac "${JVM_FLAGS[@]/#/-J}")
JVM_JAVAP=(javap "${JVM_FLAGS[@]/#/-J}")
JVM_JAR=(jar "${JVM_FLAGS[@]/#/-J}")
JVM_SCALA_CLI_RUN=()
JVM_SCALA_CLI_COMPILE=()
JVM_SCALA_CLI_COMPILE=(--server=false)
for _f in "${JVM_FLAGS[@]}"; do JVM_SCALA_CLI_COMPILE+=(--javac-opt "-J$_f"); done
JVM_SCALA_CLI_RUN=("${JVM_SCALA_CLI_COMPILE[@]}" --java-opt "${JVM_FLAGS[0]}" --java-opt "@$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/jvm-log.opts")
unset _f JAVA_TOOL_OPTIONS _JAVA_OPTIONS JDK_JAVA_OPTIONS
jvm_java() { "${JVM_JAVA[@]}" "$@"; }
jvm_javac() { "${JVM_JAVAC[@]}" "$@"; }
