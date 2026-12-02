object Main {
type Choice[A,B] = A | B
def take[A, B >: String](x: Choice[A,B]): List[A] = Nil
val y = take("ok")
summon[y.type <:< List[Nothing]]
def main(args: Array[String]): Unit = println("ok")
}
