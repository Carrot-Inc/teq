// Enum.equals is final, including for a Java-style enum.
// scalac E164
// expect: error overriding method equals in class Enum of type (x$0: Object): Boolean;
// expect: method equals of type (that: Any): Boolean cannot override final member method equals in class Enum
enum Q extends java.lang.Enum[Q]:
  case A
  override def equals(that: Any): Boolean = false
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (Q.A.equals(Q.A)))
