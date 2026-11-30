// Enum.compareTo is final, including for a Java-style enum.
// scalac E164
// expect: error overriding method compareTo in class Enum of type (x$0: Q): Int;
// expect: method compareTo of type (that: Q): Int cannot override final member method compareTo in class Enum
enum Q extends java.lang.Enum[Q]:
  case A
  override def compareTo(that: Q): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (Q.A.compareTo(Q.A)))
