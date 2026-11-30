trait T { val m: Int; println("trait=" + m) }
class Parent extends T { val m: Int = 1; println("parent=" + m) }
class Constant extends Parent { override final val m = 2 }
class Held extends Parent { override val m: Int = 3 }
trait K extends T { override final val m = 4 }
class Mix extends Parent with K
@main def main(): Unit = {
  val c: Parent = new Constant; println("constant=" + c.m)
  val h: Parent = new Held; println("held=" + h.m)
  val k: Parent = new Mix; println("mixed=" + k.m)
}
