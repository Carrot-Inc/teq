@main def probe(): Unit =
  println(RootCalls.hash(null))
  println(RootCalls.hash(1))
  val ref = new Object
  println(RootCalls.identical(ref, ref))
  println(RootCalls.present(null))
  println(RootCalls.text(7))
  println(RootCalls.stringTest("product"))
  println(RootCalls.stringCast("product"))
