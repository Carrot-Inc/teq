package p41
abstract class Base:
  def init(): Unit
  init()
class C extends Base:
  var x: Int = 0
  def init(): Unit = x = 19
object Main:
  def main(args: Array[String]): Unit = println(new C().x)
