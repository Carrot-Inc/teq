case class Record(number: Int, value: Any)
object Library:
  inline def compare(a: Any, b: Any): Boolean = a == b
  inline def hashed(): Int =
    Record(3, "three").hashCode
  inline def pair(xs: Seq[Int]): Int = xs match
    case Seq(a, b) => a + b
    case _ => 0
  inline def render(sc: StringContext): String = sc.s(7)
  def defaulted(a: Boolean = compare(7, 7L)): Boolean = a
