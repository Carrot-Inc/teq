//> using platform jvm
class A(val i: Int) extends AnyVal
class B(val l: Long) extends AnyVal

object Main:
  def read(a: A & B, pick: Boolean): Any =
    ((if pick then a else a): B)
  def main(args: Array[String]): Unit =
    try println(read(new A(7).asInstanceOf[A & B], args.isEmpty))
    catch case _: ClassCastException => println("cast")
