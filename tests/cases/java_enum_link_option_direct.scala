// java.nio.file.LinkOption constants read directly and through Any, including their identity hash.
object Main:
  def check(label: String, v: java.nio.file.LinkOption): Unit =
    println(label + " name\t" + (v.name()))
    println(label + " ordinal\t" + (v.ordinal()))
    println(label + " toString\t" + (v.toString))
    println(label + " equals self\t" + (v.equals(v)))
    println(label + " equals first\t" + (v.equals(java.nio.file.LinkOption.NOFOLLOW_LINKS)))
    println(label + " == first\t" + (v == java.nio.file.LinkOption.NOFOLLOW_LINKS))
    println(label + " hashCode==identity\t" + (v.hashCode() == System.identityHashCode(v)))
    println(label + " ##==hashCode\t" + (v.## == v.hashCode()))
    println(label + " valueOf eq\t" + (java.nio.file.LinkOption.valueOf(label) eq v))
    println(label + " match first\t" + (v match { case java.nio.file.LinkOption.NOFOLLOW_LINKS => "first"; case _ => "other" }))
    println(label + " Any toString\t" + ((v: Any).toString))
    println(label + " Any ==\t" + ((v: Any) == (v: Any)))
    println(label + " Any hashCode==identity\t" + ((v: Any).hashCode == System.identityHashCode(v)))
  def main(args: Array[String]): Unit =
    println("values\t" + java.nio.file.LinkOption.values().map(_.name()).mkString(","))
    check("NOFOLLOW_LINKS", java.nio.file.LinkOption.NOFOLLOW_LINKS)
