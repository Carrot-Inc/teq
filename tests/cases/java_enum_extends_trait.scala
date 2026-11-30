// RefChecks checks the parents of classes and exempts traits.
trait X extends java.lang.Enum[X]
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (classOf[X].getName))
