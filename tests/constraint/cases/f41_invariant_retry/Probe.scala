object Main {
class I[A]
def take[A, B >: I[String]](x: I[A] | B): List[A] = Nil
val y = take(new I[String])
summon[y.type <:< List[Nothing]]
def main(args: Array[String]): Unit = println("ok")
}
