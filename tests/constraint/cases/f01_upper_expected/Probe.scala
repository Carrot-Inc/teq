object Main {
def choose[A <: String](x: A): A = x
val x: CharSequence = choose("ok")
val y = choose("ok")
summon[y.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}
