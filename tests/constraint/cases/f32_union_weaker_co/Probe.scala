object Main {
class Co[+A]
def take[A <: String, B >: String](x: Co[A] | Co[B]): List[A] = Nil
val y = take(new Co[String])
summon[y.type <:< List[Nothing]]
def main(args: Array[String]): Unit = println("ok")
}
