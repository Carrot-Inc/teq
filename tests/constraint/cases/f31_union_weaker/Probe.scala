object Main {
def take[A <: String, B >: String](x: A | B): (List[A], List[B]) = (Nil, Nil)
val y = take("ok")
summon[y._1.type <:< List[Nothing]]
def main(args: Array[String]): Unit = println("ok")
}
