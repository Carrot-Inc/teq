package superaccessorplain

class Base extends Root:
  def m: String = "base"

class Mixed extends Base with T

object Use:
  def main(args: Array[String]): Unit =
    println(new Mixed().m)
