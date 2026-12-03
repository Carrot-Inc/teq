package p42
class Base
class Sub extends Base
trait A[+T]:
  def get(f: T => Boolean): Unit = ()
trait B extends A[Base]:
  override def get(f: Base => Boolean): Unit = { f(new Base); () }
class C extends B with A[Sub]
object Main:
  def main(args: Array[String]): Unit = new C().get((x: Sub) => true)
