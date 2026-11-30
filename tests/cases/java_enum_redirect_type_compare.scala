// java.lang.ProcessBuilder.Redirect.Type.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.lang.ProcessBuilder.Redirect.Type): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.lang.ProcessBuilder.Redirect.Type.PIPE)))
  def main(args: Array[String]): Unit =
    check("PIPE", java.lang.ProcessBuilder.Redirect.Type.PIPE)
    check("INHERIT", java.lang.ProcessBuilder.Redirect.Type.INHERIT)
    check("READ", java.lang.ProcessBuilder.Redirect.Type.READ)
    check("WRITE", java.lang.ProcessBuilder.Redirect.Type.WRITE)
    check("APPEND", java.lang.ProcessBuilder.Redirect.Type.APPEND)
