object Main {
class I[A]
def take[A >: String](x: A): I[A] = new I[A]
val y = take("ok")
summon[y.type <:< I[String]]
def main(args: Array[String]): Unit = println("ok")
}
