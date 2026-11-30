package clients.lazy_retry

import fixture.*
object Main {
  def main(args: Array[String]): Unit = {
    Lazies.touch()
    println(Lazies.n)
    try println(Lazies.x) catch { case _: RuntimeException => println("caught") }
    println(Lazies.x)
    println(Lazies.n)
  }
}
