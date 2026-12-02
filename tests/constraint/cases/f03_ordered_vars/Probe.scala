object Main {
def choose[A, B >: A](x: A, y: B): B = y
val y = choose("a", "ok")
summon[y.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}
