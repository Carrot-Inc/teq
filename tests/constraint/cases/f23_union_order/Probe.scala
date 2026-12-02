object Main {
trait C[+A]
def choose[A](x: C[A] | C[String]): A = null.asInstanceOf[A]
val x = choose(new C[String]{})
summon[x.type <:< Nothing]
def main(args: Array[String]): Unit = println("ok")
}
