class I[A]
class Contra[-A]
object Main {
 def f[A,B](a:A,b:B): Contra[I[A] & I[B]] = new Contra
 val y: Contra[I[Int] & I[String]] = f(1,"s")
}
