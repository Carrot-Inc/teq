package clients.private_field

import fixture.*
object Main {
  def main(args: Array[String]): Unit = {
    val c = new Child
    println(scala.scalajs.js.Dynamic.global.String(c.bare.asInstanceOf[scala.scalajs.js.Any]).asInstanceOf[String])
    println(scala.scalajs.js.Dynamic.global.String(c.selected.asInstanceOf[scala.scalajs.js.Any]).asInstanceOf[String])
    println(scala.scalajs.js.Dynamic.global.String(c.x.asInstanceOf[scala.scalajs.js.Any]).asInstanceOf[String])
  }
}
