// java.lang.ProcessBuilder.Redirect.Type has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.lang.ProcessBuilder.Redirect.Type, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.lang.ProcessBuilder.Redirect.Type]).compareTo(java.lang.ProcessBuilder.Redirect.Type.PIPE)))
    println(label + " generic\t" + (generic(v, java.lang.ProcessBuilder.Redirect.Type.PIPE)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.lang.ProcessBuilder.Redirect.Type.PIPE
    check("PIPE", java.lang.ProcessBuilder.Redirect.Type.PIPE, x)
    check("INHERIT", java.lang.ProcessBuilder.Redirect.Type.INHERIT, java.lang.ProcessBuilder.Redirect.Type.INHERIT)
    check("READ", java.lang.ProcessBuilder.Redirect.Type.READ, java.lang.ProcessBuilder.Redirect.Type.READ)
    check("WRITE", java.lang.ProcessBuilder.Redirect.Type.WRITE, java.lang.ProcessBuilder.Redirect.Type.WRITE)
    check("APPEND", java.lang.ProcessBuilder.Redirect.Type.APPEND, java.lang.ProcessBuilder.Redirect.Type.APPEND)
