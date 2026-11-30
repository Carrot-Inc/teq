// RefChecks checks the parents of classes and exempts traits.
// scalac E157
// expect: class X cannot extend java.lang.Enum: only enums defined with the enum syntax can
class X extends java.lang.Enum[X]("a", 0)
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (classOf[X].getName))
