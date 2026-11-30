package fixtures.value_tags

import scala.scalajs.js

object Main {
  def field(v: js.Any): String = js.Dynamic.global.String(v).asInstanceOf[String]
  def unit(v: Unit): String = "Unit"

  def main(args: Array[String]): Unit = {
    println(field(js.undefined))
    println(unit(()))
    println(field(null))
    println(field(0))
  }
}
