class Box[A](val x: A)
given Box[Int] = new Box(7)
@main def test(): Unit = {
 val f: Any = Box[Int]
 println(f.isInstanceOf[Function1[?, ?]])
}
