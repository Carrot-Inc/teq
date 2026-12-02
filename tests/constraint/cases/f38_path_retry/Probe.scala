object Main {
def identity[A](f: A => A): A => A = f
val y = identity(x => x)
summon[y.type <:< (Any => Any)]
def main(args: Array[String]): Unit = println("ok")
}
