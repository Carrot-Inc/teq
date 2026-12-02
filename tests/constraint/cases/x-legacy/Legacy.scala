//> using options -source:3.3
object Main {
type Elem[X] = X match { case List[t] => t }
def elem[X](xs: X): Elem[X] = null.asInstanceOf[Elem[X]]
val y = elem(List("ok"))
summon[y.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}
