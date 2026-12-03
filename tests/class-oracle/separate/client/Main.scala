package p41
class C extends lib.T:
  override val a: Int = 4
object Main:
  def main(args: Array[String]): Unit = println(new C().sum + lib.Box.make(7).n)

