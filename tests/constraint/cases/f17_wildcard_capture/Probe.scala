object Main {
class Box[A](val value: A)
def pick[A](b: Box[A]): A = b.value
val b: Box[? <: String] = new Box("ok")
val y = pick(b)
summon[y.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}
