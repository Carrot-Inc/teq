package p23
object Count:
  var n = 0
class V(val x: Int) extends AnyVal
object Main:
  def f(): Int =
    new V({Count.n += 1; 2})
    Count.n
  def main(args: Array[String]): Unit = println(f())
