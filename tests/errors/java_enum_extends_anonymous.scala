// RefChecks checks the parents of classes and exempts traits.
// scalac E157
// expect: anonymous class Enum[P] {...} cannot extend java.lang.Enum: only enums defined with the enum syntax can
enum P extends java.lang.Enum[P]:
  case A, B, C

object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (new java.lang.Enum[P]("a", 0) {}.name()))
