// sbt.testing.Status constants read directly and through Any, including their identity hash.
// jvm-dep: org.scala-sbt:test-interface:1.0
object Main:
  def check(label: String, v: sbt.testing.Status): Unit =
    println(label + " name\t" + (v.name()))
    println(label + " ordinal\t" + (v.ordinal()))
    println(label + " toString\t" + (v.toString))
    println(label + " equals self\t" + (v.equals(v)))
    println(label + " equals first\t" + (v.equals(sbt.testing.Status.Success)))
    println(label + " == first\t" + (v == sbt.testing.Status.Success))
    println(label + " hashCode==identity\t" + (v.hashCode() == System.identityHashCode(v)))
    println(label + " ##==hashCode\t" + (v.## == v.hashCode()))
    println(label + " valueOf eq\t" + (sbt.testing.Status.valueOf(label) eq v))
    println(label + " match first\t" + (v match { case sbt.testing.Status.Success => "first"; case _ => "other" }))
    println(label + " Any toString\t" + ((v: Any).toString))
    println(label + " Any ==\t" + ((v: Any) == (v: Any)))
    println(label + " Any hashCode==identity\t" + ((v: Any).hashCode == System.identityHashCode(v)))
  def main(args: Array[String]): Unit =
    println("values\t" + sbt.testing.Status.values().map(_.name()).mkString(","))
    check("Success", sbt.testing.Status.Success)
    check("Error", sbt.testing.Status.Error)
    check("Failure", sbt.testing.Status.Failure)
    check("Skipped", sbt.testing.Status.Skipped)
    check("Ignored", sbt.testing.Status.Ignored)
    check("Canceled", sbt.testing.Status.Canceled)
    check("Pending", sbt.testing.Status.Pending)
