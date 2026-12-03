package p21
abstract class Base:
  def init(): Unit
  init()
class C extends Base:
  var x: Int = scala.compiletime.uninitialized
  def init(): Unit = x = 19
object Main:
  def main(args: Array[String]): Unit = println(new C().x)
