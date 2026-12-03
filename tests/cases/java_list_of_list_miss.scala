//> using platform jvm
// split-watch: jvm
// `java.util.List.of` on the JVM, whose element read misses on the interface first (`lastIndexOf`): the call's code
// reaches the std's runtime helper, whose body is typed for the program's output, and a user's run checks none of the
// library's classes (dotty's RefChecks runs over the run's units), whichever of the interface's members were entered
// first.
@main def run(): Unit =
  val l: java.util.List[String] = java.util.List.of("x", "y", "x")
  println(l.lastIndexOf("x"))
  println(l.indexOf("y"))
