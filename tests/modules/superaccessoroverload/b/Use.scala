package superaccessoroverload

class Base extends Root:
  def m(x: Int): String = "int " + x
  def m(x: String): String = "text " + x

class Mixed extends Base with T

object Use:
  def main(args: Array[String]): Unit =
    val v = new Mixed
    println(v.m(4))
    println(v.m("abc"))
