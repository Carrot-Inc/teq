package p02
class Box:
  val f = () => { class Local(val x: Int); new Local(7).x }
object Main:
  def main(args: Array[String]): Unit = println(new Box().f())
