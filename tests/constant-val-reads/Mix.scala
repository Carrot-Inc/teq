trait R { val m: Int }
class P extends R { val m: Int = 1; println(m) }
trait K extends R { override final val m = 4 }
class C extends P with K
@main def main(): Unit = println((new C: R).m)
