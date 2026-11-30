// A sbt.testing.Status constant reports its declaring enum.
// jvm-dep: org.scala-sbt:test-interface:1.0
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (sbt.testing.Status.Success.getDeclaringClass == classOf[sbt.testing.Status]))
