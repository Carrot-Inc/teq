object Main {
enum E[A] { case S(value: String) extends E[String]; case I(value: Int) extends E[Int] }
def get[A](e: E[A]): A = e match { case E.S(s) => s; case E.I(i) => i }
val y = get(E.S("ok"))
summon[y.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}
