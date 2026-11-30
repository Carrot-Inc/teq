trait R { val m: Int; println("R=" + m) }
trait K extends R { override final val m = 4 }
trait O extends R { override val m: Int; println("O=" + m) }
class Left extends K with O
class Right extends O with K
@main def main(): Unit = { val l: R = new Left; println(l.m); val r: R = new Right; println(r.m) }
