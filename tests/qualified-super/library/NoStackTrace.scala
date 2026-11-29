class C extends RuntimeException with scala.util.control.NoStackTrace
object Main { def main(args: Array[String]): Unit = { val c = new C; println(c.fillInStackTrace() eq c); println(c.getStackTrace.length > 0) } }
