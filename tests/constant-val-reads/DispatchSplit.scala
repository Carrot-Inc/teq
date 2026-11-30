trait R { def m: AnyRef }
class P extends R {
  val m: String = "parent"
  println("ctor=" + m)
}
trait K extends R { override final val m = "constant" }
class C extends P with K

@main def main(): Unit = {
  val c = new C
  println("R=" + (c: R).m)
  println("P=" + (c: P).m)
}
