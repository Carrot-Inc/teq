class A
object A { given CanEqual[Int, Int] = CanEqual.derived }
class B
object Main { def main(args: Array[String]): Unit = println(new A == new B) }
