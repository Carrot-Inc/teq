package accessors.illegal

class X
class Y extends X
trait Base[+T] { def foo: T = null.asInstanceOf[T] }
trait Wide extends Base[X] { override def foo: X = new X }
trait Narrow extends Base[Y] {
  override def foo: Y = new Y
  def fromSuper: Y = super.foo
}
