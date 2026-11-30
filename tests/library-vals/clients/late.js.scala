package clients.late

import fixture.*
object Main {
  def main(args: Array[String]): Unit = {
    println(scala.scalajs.js.Dynamic.global.String(Late.a.asInstanceOf[scala.scalajs.js.Any]).asInstanceOf[String])
    println(scala.scalajs.js.Dynamic.global.String(Late.s.asInstanceOf[scala.scalajs.js.Any]).asInstanceOf[String])
    println(Late.n)
  }
}
