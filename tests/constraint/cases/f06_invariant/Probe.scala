object Main {
class Inv[A](val value: A)
def select[A <: String](x: Inv[A]): Inv[A] = x
val y = select(new Inv("ok"))
summon[y.type <:< Inv[String]]
def main(args: Array[String]): Unit = println("ok")
}
