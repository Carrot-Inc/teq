object Main {
trait Contra[-A]
def select[A >: String](x: Contra[A]): Contra[A] = x
val y = select(new Contra[CharSequence]{})
summon[y.type <:< Contra[CharSequence]]
def main(args: Array[String]): Unit = println("ok")
}
