object Main {
type A = { type T <: String }
type B = { type T <: CharSequence }
summon[A <:< B]
def main(args: Array[String]): Unit = println("ok")
}
