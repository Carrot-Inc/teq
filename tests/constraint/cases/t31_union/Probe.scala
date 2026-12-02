object Main {
def take[A <: String, B >: String](x: A | B): (List[A], List[B]) = (Nil, Nil)
val y = take("ok")
def main(args: Array[String]): Unit = println("ok")
}
