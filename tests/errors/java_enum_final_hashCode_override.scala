// Enum.hashCode is final, including for a Java-style enum.
// scalac E164
// expect: error overriding method hashCode in class Enum of type (): Int;
// expect: method hashCode of type (): Int cannot override final member method hashCode in class Enum
enum Q extends java.lang.Enum[Q]:
  case A
  override def hashCode(): Int = 1
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (Q.A.hashCode()))
