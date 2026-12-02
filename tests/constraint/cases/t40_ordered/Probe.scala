object Main {
def f[A, B >: A](g: A => B): (List[A], List[B]) = (Nil,Nil)
val y = f(x => x)
def main(args: Array[String]): Unit = println("ok")
}
