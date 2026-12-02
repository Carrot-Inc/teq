object Main {
 def make[A](a:A):List[A]=List(a)
 def f[T <: String](x:T):List[Int]|List[String]=make(x)
}
