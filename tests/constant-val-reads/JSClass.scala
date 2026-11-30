import scala.scalajs.js
class J extends js.Object { final val m = "x" }
@main def main(): Unit = {
  val j = new J
  println(j.m)
  println(js.Dynamic.global.Object.prototype.hasOwnProperty.call(j, "m"))
  println(js.Dynamic.global.Object.keys(j).join(","))
  js.Dynamic.global.Object.freeze(j)
  println(j.m)
}
