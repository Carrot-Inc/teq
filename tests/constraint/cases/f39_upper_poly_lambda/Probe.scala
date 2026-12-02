object Main {
def f[A <: String](g: A => CharSequence): List[A] = Nil
val y = f(x => x)
summon[y.type <:< List[Nothing]]
def main(args: Array[String]): Unit = println("ok")
}
