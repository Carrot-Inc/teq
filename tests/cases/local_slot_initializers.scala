// Nested locals keep their values across pattern projections, early exits, loops and copies of a finalizer.
final class Named(val n: Int)
object Main:
  def pair(p: (Int, Int)): Int =
    val (a, b) = p
    if a > b then a else b
  def branch(b: Boolean): Long =
    val x: Long = if b then return 7L else 9L
    x + 1L
  def whole(): Long =
    val x: Long = return 11L
    x + 1L
  def thrown(b: Boolean): Long =
    val x: Long = if b then throw new IllegalArgumentException else 13L
    x + 1L
  def wholeThrow(): Long =
    val x: Long = throw new IllegalArgumentException
    x + 1L
  def mutable(n: Int): Int =
    var a = try { val b = n; b } catch { case _: Exception => 0 }
    var c = n match
      case 0 => a
      case _ => n
    val d = { var i = 0; while i < c do i += 1; i }
    c += d
    a = c
    a
  def named(b: Boolean): Int =
    val r: Named = if b then new Named(1) else new Named(2)
    r.n
  def copies(n: Int): Long =
    try
      if n < 0 then return 2L
      if n == 0 then throw new IllegalArgumentException
      4L
    finally
      val v = { val w = n + 1; w + 2 }
      try println(v) finally println("done")
  def main(args: Array[String]): Unit =
    println(pair((3, 7)))
    println(branch(true))
    println(branch(false))
    println(whole())
    println(thrown(false))
    try println(thrown(true)) catch { case _: IllegalArgumentException => println("branch") }
    try println(wholeThrow()) catch { case _: IllegalArgumentException => println("whole") }
    println(mutable(3))
    println(named(false))
    println(copies(-1))
    try println(copies(0)) catch { case _: IllegalArgumentException => println("zero") }
    println(copies(1))
