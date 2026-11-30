trait A { val m: Int; println("abstract=" + m) }
class X extends A { final val m = 2 }
class P { val m: Int = 1; println("concrete=" + m) }
class Y extends P { override final val m = 2 }
class Z extends P { override val m: Int = 3 }
@main def main(): Unit = {
  val x: A = new X; println(x.m)
  val y: P = new Y; println(y.m)
  val z: P = new Z; println(z.m)
}
