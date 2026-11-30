package clients.private_field

import fixture.*
object Main {
  def main(args: Array[String]): Unit = {
    val c = new Child
    println(c.bare)
    println(c.selected)
    println(c.x)
  }
}
