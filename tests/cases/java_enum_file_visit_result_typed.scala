// java.nio.file.FileVisitResult has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.nio.file.FileVisitResult, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.nio.file.FileVisitResult]).compareTo(java.nio.file.FileVisitResult.CONTINUE)))
    println(label + " generic\t" + (generic(v, java.nio.file.FileVisitResult.CONTINUE)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.nio.file.FileVisitResult.CONTINUE
    check("CONTINUE", java.nio.file.FileVisitResult.CONTINUE, x)
    check("TERMINATE", java.nio.file.FileVisitResult.TERMINATE, java.nio.file.FileVisitResult.TERMINATE)
    check("SKIP_SUBTREE", java.nio.file.FileVisitResult.SKIP_SUBTREE, java.nio.file.FileVisitResult.SKIP_SUBTREE)
    check("SKIP_SIBLINGS", java.nio.file.FileVisitResult.SKIP_SIBLINGS, java.nio.file.FileVisitResult.SKIP_SIBLINGS)
