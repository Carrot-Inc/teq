object Main {
trait Ord[A]
def take[A <: Ord[A]](f: A => A): List[A] = Nil
val y = take(x=>x)
summon[y.type <:< List[Nothing]]
def main(args: Array[String]): Unit = println("ok")
}
