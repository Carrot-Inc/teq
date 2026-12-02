package object api:
  extension (x: Int) def f: Int = x + 10
package app {
  object Main {
    def main(args: Array[String]): Unit = {
      import api.*
      println(3.f)
    }
  }
}
