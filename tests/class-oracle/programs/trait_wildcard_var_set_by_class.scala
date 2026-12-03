package p40
trait T:
  var x: Int = scala.compiletime.uninitialized
class C extends T:
  x = 9
object Main:
  def main(args: Array[String]): Unit = println(new C().x)
