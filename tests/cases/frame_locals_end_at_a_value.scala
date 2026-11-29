// The nested returns and constructor loop are adapted from scala3 tests/run/t10032.scala
// and tests/run/exceptions-2.scala (Apache-2.0, see tests/scala3/README.md).
class Counter:
  var count = 1
  try ()
  finally
    while count > 0 do count -= 1

object Main:
  def afterJoin(flag: Boolean, left: (Int, Int), right: (Int, Int)): Int =
    val (a, b) = if flag then left else right
    a + b

  def nestedReturns(n: Int): Int =
    try return n
    finally
      try return n + 1
      finally return n + 2

  def guarded(flag: Boolean): Int =
    try if flag then 3 else 5
    finally
      try println(if flag then "a" else "b")
      catch case _: RuntimeException => ()

  def main(args: Array[String]): Unit =
    println(afterJoin(false, (1, 2), (3, 4)))
    println(nestedReturns(4))
    println(guarded(true))
    println(new Counter().count)
