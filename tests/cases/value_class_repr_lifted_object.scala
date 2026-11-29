class W[A](val x: A) extends AnyVal
object Main:
  def read[A](w: W[A]): A = List(w).map((p: W[A]) => p.x).head
  def ordinary(a: Any): Any = List(a).map((p: Any) => p).head
  def main(args: Array[String]): Unit =
    println(read(new W("value")))
    println(ordinary("ordinary"))
