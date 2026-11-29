//> using platform jvm
class A(val i: Int) extends AnyVal
class B(val l: Long) extends AnyVal
class C(val ref: Any) extends AnyVal

object Main:
  def read(a: A & B & C, pick: Boolean): Any =
    ((if pick then a else a): B & C).ref

  def main(args: Array[String]): Unit =
    try
      val a = new A(7).asInstanceOf[A & B & C]
      println(read(a, args.isEmpty))
    catch case _: ClassCastException => println("cast")
