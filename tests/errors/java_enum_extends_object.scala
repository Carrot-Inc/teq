// RefChecks checks the parents of classes and exempts traits.
// scalac E157
// expect: object X cannot extend java.lang.Enum: only enums defined with the enum syntax can
enum P extends java.lang.Enum[P]:
  case A, B, C
object X extends java.lang.Enum[P]("a", 0)
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (X.name()))
