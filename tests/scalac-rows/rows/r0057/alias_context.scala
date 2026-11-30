@main def test(): Unit = {
  type A = Int ?=> x.type
  val x = new Object
  val y: A = x
  println("ok")
}
