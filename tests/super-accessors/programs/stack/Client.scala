import accessors.stack._

class C extends Parent with One with Two with Three

object Main {
  def main(args: Array[String]): Unit = {
    println(new C().f())
  }
}
