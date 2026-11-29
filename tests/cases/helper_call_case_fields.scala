final class Field(val name: String, val n: Int):
  override def hashCode(): Int = { println("hash " + name); n }
  override def equals(other: Any): Boolean =
    println("equals " + name)
    other match
      case f: Field => n == f.n
      case _ => false

case class Pair(first: Any, second: Any)

object Main:
  def pair(n: Int): Pair = Pair(new Field("first", 1), new Field("second", n))
  def main(args: Array[String]): Unit =
    val a = pair(2)
    val b = pair(2)
    println(a.hashCode() == b.hashCode())
    println(a.equals(b))
    println(a.equals(pair(3)))
