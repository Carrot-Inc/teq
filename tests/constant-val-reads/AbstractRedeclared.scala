trait R { val m: Int }
abstract class P extends R { override val m: Int }
trait K extends R { override final val m = 4 }
class C extends P with K
@main def main(): Unit = println((new C: R).m)
