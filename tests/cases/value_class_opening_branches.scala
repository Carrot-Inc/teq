//> using platform jvm
class Count(val value: Long) extends AnyVal

object Main:
  var calls = 0
  def missing[A]: A =
    calls += 1
    null.asInstanceOf[A]

  def conditional(b: Boolean): Long =
    (if b then missing[Count] else new Count(4L)).value

  def matched(n: Int): Long =
    (n match
      case 0 => missing[Count]
      case _ => new Count(5L)
    ).value

  def handled(b: Boolean): Long =
    (try
      if b then throw new IllegalArgumentException
      missing[Count]
    catch case _: IllegalArgumentException => missing[Count]
    ).value

  def main(args: Array[String]): Unit =
    println(conditional(true))
    println(conditional(false))
    println(matched(0))
    println(matched(1))
    println(handled(true))
    println(handled(false))
    println(calls)
