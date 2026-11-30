// java.lang.Thread.State constants read directly and through Any, including their identity hash.
object Main:
  def check(label: String, v: java.lang.Thread.State): Unit =
    println(label + " name\t" + (v.name()))
    println(label + " ordinal\t" + (v.ordinal()))
    println(label + " toString\t" + (v.toString))
    println(label + " equals self\t" + (v.equals(v)))
    println(label + " equals first\t" + (v.equals(java.lang.Thread.State.NEW)))
    println(label + " == first\t" + (v == java.lang.Thread.State.NEW))
    println(label + " hashCode==identity\t" + (v.hashCode() == System.identityHashCode(v)))
    println(label + " ##==hashCode\t" + (v.## == v.hashCode()))
    println(label + " valueOf eq\t" + (java.lang.Thread.State.valueOf(label) eq v))
    println(label + " match first\t" + (v match { case java.lang.Thread.State.NEW => "first"; case _ => "other" }))
    println(label + " Any toString\t" + ((v: Any).toString))
    println(label + " Any ==\t" + ((v: Any) == (v: Any)))
    println(label + " Any hashCode==identity\t" + ((v: Any).hashCode == System.identityHashCode(v)))
  def main(args: Array[String]): Unit =
    println("values\t" + java.lang.Thread.State.values().map(_.name()).mkString(","))
    check("NEW", java.lang.Thread.State.NEW)
    check("RUNNABLE", java.lang.Thread.State.RUNNABLE)
    check("BLOCKED", java.lang.Thread.State.BLOCKED)
    check("WAITING", java.lang.Thread.State.WAITING)
    check("TIMED_WAITING", java.lang.Thread.State.TIMED_WAITING)
    check("TERMINATED", java.lang.Thread.State.TERMINATED)
