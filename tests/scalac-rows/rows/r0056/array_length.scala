def make[T: scala.reflect.ClassTag] = new Array[T]("3")
@main def test(): Unit = println(make[Int].length)
