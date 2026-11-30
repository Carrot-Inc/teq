// A sbt.testing.Status constant may be assigned to Enum[?].
// jvm-dep: org.scala-sbt:test-interface:1.0
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = sbt.testing.Status.Success
    println("Enum parent\t" + (x eq sbt.testing.Status.Success))
