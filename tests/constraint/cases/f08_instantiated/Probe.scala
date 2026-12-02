object Main {
def id[A](x: A): A = x
val x = id("ok")
val y: CharSequence = id(x)
summon[x.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}
