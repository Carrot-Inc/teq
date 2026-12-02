enum E[+T] { case A() extends E[Int]; case C() extends E[String] }
object Main {
 def f[T](e:E[T]): T = e match { case E.A() | E.C() => 42 }
}
