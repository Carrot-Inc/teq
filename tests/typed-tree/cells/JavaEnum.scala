// A Java-style enum, whose constructor's call takes the arguments its completion adds.
enum Color extends java.lang.Enum[Color] { case Red, Green }
object Main { def main(args: Array[String]): Unit = println(Color.Green.ordinal) }
