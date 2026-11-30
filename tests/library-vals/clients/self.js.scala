package clients.self

import fixture.*
object Main {
  def main(args: Array[String]): Unit = {
    println(Self.same)
    println(scala.scalajs.js.Dynamic.global.String(Self.early.asInstanceOf[scala.scalajs.js.Any]).asInstanceOf[String])
  }
}
