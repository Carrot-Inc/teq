@main def test(): Unit = {
 val f = [A <: String] => (a: A) => a
 println(f[Int](1))
}
