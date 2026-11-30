// Enum.getDeclaringClass is final, including for a Java-style enum.
// scalac E164
// expect: error overriding method getDeclaringClass in class Enum of type (): Class[Q];
// expect: method getDeclaringClass of type (): Class[Q] cannot override final member method getDeclaringClass in class Enum
enum Q extends java.lang.Enum[Q]:
  case A
  override def getDeclaringClass(): Class[Q] = classOf[Q]
object Main:
  def main(args: Array[String]): Unit =
    println("ran\t" + (Q.A.getDeclaringClass() == classOf[Q]))
