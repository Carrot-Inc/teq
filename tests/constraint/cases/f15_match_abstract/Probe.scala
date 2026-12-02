object Main {
type Elem[X] = X match { case List[t] => t }
def f[X <: List[String]](x: X): String = {
  val y = null.asInstanceOf[Elem[X]]
  y
}
def main(args: Array[String]): Unit = println("ok")
}
