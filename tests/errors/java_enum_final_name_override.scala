// Enum.name is final, including for a Java-style enum.
// scalac E164
// expect: error overriding method name in class Enum of type (): String;
// expect: method name of type (): String cannot override final member method name in class Enum
enum Q extends java.lang.Enum[Q]:
  case A
  override def name(): String = "x"
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (Q.A.name()))
