trait TC[A]:
  extension (x: A) def f: Int
given base[A]: TC[A] with
  extension (x: A) def f: Int = 10
given derived[A]: base[A] with
  extension (x: A) override def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: TC[Int] = derived[Int]
    import a.*
    println(2.f)
