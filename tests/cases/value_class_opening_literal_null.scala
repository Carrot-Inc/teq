//> using platform jvm
class jvm(template: String) extends scala.annotation.StaticAnnotation

class Count(val value: Int) extends AnyVal

object Main {
  @jvm("aconst_null") def missing[A](): A = null.asInstanceOf[A]
  def read(count: Count): Int = count.value
  def main(args: Array[String]): Unit = println(read(missing[Count]()))
}
