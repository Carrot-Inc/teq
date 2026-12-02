package eob

import eoa.*

@main def main(): Unit =
  val o: Ops = More()
  import o.*
  println(3.foo(2))
