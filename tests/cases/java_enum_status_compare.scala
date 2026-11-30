// sbt.testing.Status.compareTo returns the difference of ordinals.
// jvm-dep: org.scala-sbt:test-interface:1.0
object Main:
  def check(label: String, v: sbt.testing.Status): Unit =
    println(label + " compareTo first\t" + (v.compareTo(sbt.testing.Status.Success)))
  def main(args: Array[String]): Unit =
    check("Success", sbt.testing.Status.Success)
    check("Error", sbt.testing.Status.Error)
    check("Failure", sbt.testing.Status.Failure)
    check("Skipped", sbt.testing.Status.Skipped)
    check("Ignored", sbt.testing.Status.Ignored)
    check("Canceled", sbt.testing.Status.Canceled)
    check("Pending", sbt.testing.Status.Pending)
