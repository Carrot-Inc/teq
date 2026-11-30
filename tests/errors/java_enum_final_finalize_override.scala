// Enum.finalize is final, including for a Java-style enum.
// scalac E164
// expect: error overriding method finalize in class Enum of type (): Unit;
// expect: method finalize of type (): Unit cannot override final member method finalize in class Enum
enum Q extends java.lang.Enum[Q]:
  case A
  override protected def finalize(): Unit = ()
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (Q.A.name()))
