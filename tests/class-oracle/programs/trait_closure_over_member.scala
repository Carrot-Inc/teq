package p05
trait T:
  def n: Int
  def f = () => n
class C extends T:
  def n = 8
object Main:
  def main(args: Array[String]): Unit = println(new C().f())
