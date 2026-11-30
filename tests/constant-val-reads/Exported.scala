import scala.scalajs.js.annotation.{JSExport, JSExportTopLevel}
trait H { val m: String }
class X extends H { @JSExport("answer") final val m = "x" }
@JSExportTopLevel("make") def make(): H = new X
@main def main(): Unit = println(make().m)
