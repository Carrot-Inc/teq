class Parent:
  override def toString(): String = "Parent.toString"
  override def equals(other: Any): Boolean =
    println("Parent.equals")
    true
trait Decorate:
  override def toString(): String = "Decorate:" + super.toString()
class Child extends Parent with Decorate
class Count(val value: Int) extends AnyVal

@main def probe(): Unit =
  val child = new Child
  println(child.toString())
  println(child.equals(new Object))
  println(new Count(13).hashCode())
