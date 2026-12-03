import scala.compiletime.summonFrom
trait Base
class A extends Base with java.io.Serializable
class B extends Base with java.io.Serializable
class C extends Base with java.lang.Comparable[C] { def compareTo(o: C) = 0 }
class D extends Base with java.lang.Comparable[C] { def compareTo(o: C) = 0 }
inline def serOf[T](t: T): String = summonFrom {
  case _: (T <:< java.io.Serializable) => "Serializable kept"
  case _ => "Serializable dropped"
}
inline def cmpOf[T](t: T): String = summonFrom {
  case _: (T <:< java.lang.Comparable[C]) => "Comparable kept"
  case _ => "Comparable dropped"
}
object Main {
  def pick(c: Boolean) = if (c) new A else new B
  def pickC(c: Boolean) = if (c) new C else new D
  def main(args: Array[String]): Unit = {
    println(serOf(pick(true)))
    println(cmpOf(pickC(true)))
  }
}
