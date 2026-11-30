// P constants read directly and through Any, including their identity hash.
enum P extends java.lang.Enum[P]:
  case A, B, C
object Main:
  def check(label: String, v: P): Unit =
    println(label + " name\t" + (v.name()))
    println(label + " ordinal\t" + (v.ordinal()))
    println(label + " toString\t" + (v.toString))
    println(label + " equals self\t" + (v.equals(v)))
    println(label + " equals first\t" + (v.equals(P.A)))
    println(label + " == first\t" + (v == P.A))
    println(label + " hashCode==identity\t" + (v.hashCode() == System.identityHashCode(v)))
    println(label + " ##==hashCode\t" + (v.## == v.hashCode()))
    println(label + " valueOf eq\t" + (P.valueOf(label) eq v))
    println(label + " match first\t" + (v match { case P.A => "first"; case _ => "other" }))
    println(label + " Any toString\t" + ((v: Any).toString))
    println(label + " Any ==\t" + ((v: Any) == (v: Any)))
    println(label + " Any hashCode==identity\t" + ((v: Any).hashCode == System.identityHashCode(v)))
  def main(args: Array[String]): Unit =
    println("values\t" + P.values.map(_.name()).mkString(","))
    check("A", P.A)
    check("B", P.B)
    check("C", P.C)
