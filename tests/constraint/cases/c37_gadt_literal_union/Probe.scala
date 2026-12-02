sealed trait E[+T]
case class Small() extends E[1 | 2]
object Main {
 def f[T](e:E[T]): T = e match { case _:Small => 3 }
}
