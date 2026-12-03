package p36
class C @annotation.publicInBinary private (val x: Int)
object C:
  inline def make(x: Int): C = new C(x)
object Main:
  def main(args: Array[String]): Unit = println(C.make(31).x)
