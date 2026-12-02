object Main {
def f[A, B >: A](g: A => B): (List[A], List[B]) = (Nil,Nil)
val y = f(x => x)
summon[y._1.type <:< List[Nothing]]
summon[y._2.type <:< List[Nothing]]
def main(args: Array[String]): Unit = println("ok")
}
