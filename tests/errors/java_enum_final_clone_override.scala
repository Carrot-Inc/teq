// Enum.clone is final, including for a Java-style enum.
// scalac E164
// expect: error overriding method clone in class Enum of type (): Object;
// expect: method clone of type (): AnyRef cannot override final member method clone in class Enum
enum Q extends java.lang.Enum[Q]:
  case A
  override def clone(): AnyRef = this
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (Q.A.clone() eq Q.A))
