trait R { def m: Int }
trait Q extends R { def m: Int = 1 }
class P extends Q
trait K extends R { override final val m = 4 }
class C extends P with K
@main def main(): Unit = println((new C: R).m)
