// java.lang.Thread.State.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.lang.Thread.State): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.lang.Thread.State.NEW)))
  def main(args: Array[String]): Unit =
    check("NEW", java.lang.Thread.State.NEW)
    check("RUNNABLE", java.lang.Thread.State.RUNNABLE)
    check("BLOCKED", java.lang.Thread.State.BLOCKED)
    check("WAITING", java.lang.Thread.State.WAITING)
    check("TIMED_WAITING", java.lang.Thread.State.TIMED_WAITING)
    check("TERMINATED", java.lang.Thread.State.TERMINATED)
