// java.lang.Thread.State has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.lang.Thread.State, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.lang.Thread.State]).compareTo(java.lang.Thread.State.NEW)))
    println(label + " generic\t" + (generic(v, java.lang.Thread.State.NEW)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.lang.Thread.State.NEW
    check("NEW", java.lang.Thread.State.NEW, x)
    check("RUNNABLE", java.lang.Thread.State.RUNNABLE, java.lang.Thread.State.RUNNABLE)
    check("BLOCKED", java.lang.Thread.State.BLOCKED, java.lang.Thread.State.BLOCKED)
    check("WAITING", java.lang.Thread.State.WAITING, java.lang.Thread.State.WAITING)
    check("TIMED_WAITING", java.lang.Thread.State.TIMED_WAITING, java.lang.Thread.State.TIMED_WAITING)
    check("TERMINATED", java.lang.Thread.State.TERMINATED, java.lang.Thread.State.TERMINATED)
