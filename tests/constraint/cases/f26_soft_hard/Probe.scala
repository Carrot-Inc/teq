object Main {
def id[A](x: A, y: A): A = x
val soft = id(1, "ok")
val hard: Int | String = soft
val y = id(hard, hard)
summon[y.type <:< (Int | String)]
def main(args: Array[String]): Unit = println("ok")
}
