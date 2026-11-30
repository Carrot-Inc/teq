// Enum.ordinal is final, including for a Java-style enum.
// scalac E164
// expect: error overriding method ordinal in class Enum of type (): Int;
// expect: method ordinal of type (): Int cannot override final member method ordinal in class Enum
enum Q extends java.lang.Enum[Q]:
  case A
  override def ordinal(): Int = 9
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (Q.A.ordinal()))
