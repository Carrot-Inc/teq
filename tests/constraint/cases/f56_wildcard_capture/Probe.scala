object Main {
class Box[A](val a: A)
def read[A](b: Box[A]): A = b.a
val b: Box[? <: String] = new Box("ok")
val x = read(b)
summon[x.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}
