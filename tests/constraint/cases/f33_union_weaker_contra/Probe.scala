object Main {
trait Sink[-A]
def take[A <: String, B >: String](x: Sink[A] & Sink[B]): Sink[A] = x
val y = take(new Sink[CharSequence]{})
summon[y.type <:< Sink[String]]
def main(args: Array[String]): Unit = println("ok")
}
