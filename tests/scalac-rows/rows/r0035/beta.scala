@main def test(): Unit = {
  var x = 1
  println(((a: Int) => { x = 2; a })(x))
}
