trait Object
class A extends Object
class B extends Object
class Box[T](val value: T)
def choose(b: Boolean) = if b then new A else new B
@main def run(): Unit =
  val b = new Box(choose(true))
  val c: Box[Object] = b
  println(1)
