object Main {
class I[A]
def f[A](x: I[A | String], y: I[A]): A = null.asInstanceOf[A]
val y = f(new I[Int | String], new I[Int])
summon[y.type <:< Int]
def main(args: Array[String]): Unit = println("ok")
}
