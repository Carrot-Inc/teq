import scala.reflect.ClassTag
trait A {
  type T
  given tag: ClassTag[T]
  def make = new Array[T](1)
}
class B extends A {
  type T = Int
  given tag: ClassTag[Int] = ClassTag.Int
}
@main def test(): Unit = println(new B().make(0))
