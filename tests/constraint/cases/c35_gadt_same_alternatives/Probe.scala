enum E[+T] { case A() extends E[Int]; case B() extends E[Int]; case C() extends E[String] }
object Main {
 def f[T](e:E[T]): T = e match { case E.A() | E.B() => 42; case E.C() => "x" }
}
