// java.lang.ProcessBuilder.Redirect.Type constants read directly and through Any, including their identity hash.
object Main:
  def check(label: String, v: java.lang.ProcessBuilder.Redirect.Type): Unit =
    println(label + " name\t" + (v.name()))
    println(label + " ordinal\t" + (v.ordinal()))
    println(label + " toString\t" + (v.toString))
    println(label + " equals self\t" + (v.equals(v)))
    println(label + " equals first\t" + (v.equals(java.lang.ProcessBuilder.Redirect.Type.PIPE)))
    println(label + " == first\t" + (v == java.lang.ProcessBuilder.Redirect.Type.PIPE))
    println(label + " hashCode==identity\t" + (v.hashCode() == System.identityHashCode(v)))
    println(label + " ##==hashCode\t" + (v.## == v.hashCode()))
    println(label + " valueOf eq\t" + (java.lang.ProcessBuilder.Redirect.Type.valueOf(label) eq v))
    println(label + " match first\t" + (v match { case java.lang.ProcessBuilder.Redirect.Type.PIPE => "first"; case _ => "other" }))
    println(label + " Any toString\t" + ((v: Any).toString))
    println(label + " Any ==\t" + ((v: Any) == (v: Any)))
    println(label + " Any hashCode==identity\t" + ((v: Any).hashCode == System.identityHashCode(v)))
  def main(args: Array[String]): Unit =
    println("values\t" + java.lang.ProcessBuilder.Redirect.Type.values().map(_.name()).mkString(","))
    check("PIPE", java.lang.ProcessBuilder.Redirect.Type.PIPE)
    check("INHERIT", java.lang.ProcessBuilder.Redirect.Type.INHERIT)
    check("READ", java.lang.ProcessBuilder.Redirect.Type.READ)
    check("WRITE", java.lang.ProcessBuilder.Redirect.Type.WRITE)
    check("APPEND", java.lang.ProcessBuilder.Redirect.Type.APPEND)
