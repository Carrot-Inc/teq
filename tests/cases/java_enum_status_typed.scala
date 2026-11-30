// sbt.testing.Status has the same state through Enum, Comparable and an F-bound.
// jvm-dep: org.scala-sbt:test-interface:1.0
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: sbt.testing.Status, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[sbt.testing.Status]).compareTo(sbt.testing.Status.Success)))
    println(label + " generic\t" + (generic(v, sbt.testing.Status.Success)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = sbt.testing.Status.Success
    check("Success", sbt.testing.Status.Success, x)
    check("Error", sbt.testing.Status.Error, sbt.testing.Status.Error)
    check("Failure", sbt.testing.Status.Failure, sbt.testing.Status.Failure)
    check("Skipped", sbt.testing.Status.Skipped, sbt.testing.Status.Skipped)
    check("Ignored", sbt.testing.Status.Ignored, sbt.testing.Status.Ignored)
    check("Canceled", sbt.testing.Status.Canceled, sbt.testing.Status.Canceled)
    check("Pending", sbt.testing.Status.Pending, sbt.testing.Status.Pending)
