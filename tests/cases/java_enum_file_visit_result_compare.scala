// java.nio.file.FileVisitResult.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.nio.file.FileVisitResult): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.nio.file.FileVisitResult.CONTINUE)))
  def main(args: Array[String]): Unit =
    check("CONTINUE", java.nio.file.FileVisitResult.CONTINUE)
    check("TERMINATE", java.nio.file.FileVisitResult.TERMINATE)
    check("SKIP_SUBTREE", java.nio.file.FileVisitResult.SKIP_SUBTREE)
    check("SKIP_SIBLINGS", java.nio.file.FileVisitResult.SKIP_SIBLINGS)
