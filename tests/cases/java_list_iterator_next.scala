//> using platform jvm
// split-watch: jvm
// `listIterator()` of a `java.util.ArrayList`, then `next()` on the JDK's `ListIterator` interface: an interface
// call on the JVM.
@main def run(): Unit =
  val l = new java.util.ArrayList[String]()
  l.add("x")
  l.add("y")
  val it = l.listIterator()
  println(it.next())
  val all: java.util.List[String] = l
  println(all.listIterator(1).next())
