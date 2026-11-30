// An enum case may extend its enum. An external class may not.
// scalac E125
// expect: class X in package <empty> extends enum P, but extending enums is prohibited.
enum P extends java.lang.Enum[P]:
  case A, B, C
class X extends P
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (classOf[X].getName))
