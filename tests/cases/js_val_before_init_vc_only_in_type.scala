// A field mentions a value class only in its type. Its initialiser throws before a value exists.
class V(val i: Int) extends AnyVal
object Holder { val value: V = throw new RuntimeException("no V") }
object Main { def main(args: Array[String]): Unit = {
  try { Holder.value } catch {
    case e: Throwable =>
      val cause = e.getCause
      println(if (cause == null) e.getMessage else cause.getMessage)
  }
} }
