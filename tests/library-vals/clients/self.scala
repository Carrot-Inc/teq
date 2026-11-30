package clients.self

import fixture.*
object Main {
  def main(args: Array[String]): Unit = {
    println(Self.same)
    println(Self.early)
  }
}
