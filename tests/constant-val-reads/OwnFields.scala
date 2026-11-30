import scala.scalajs.js.annotation.JSExportTopLevel
class P { val m: Int = 1 }
class X extends P { override final val m = 2 }
@JSExportTopLevel("make") def make(): P = new X
@main def main(): Unit = println(make().m)
