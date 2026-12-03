// A comparison's state given back: a match type stuck on an abstract scrutinee and others reduced (the reductions under
// way, pushed and popped), then reductions after them.
type Elem[X] = X match
  case List[t] => t
  case Option[t] => t
  case String => Char

def head(xs: List[Int]): Elem[List[Int]] = xs.head
def opt(o: Option[String]): Elem[Option[String]] = o.getOrElse("none")
def char(s: String): Elem[String] = s.head
def stuck[X](x: X): List[Elem[X]] = Nil
def again[X <: List[Int]](x: X): Elem[List[Int]] = x.head

@main def main(): Unit =
  println(head(List(3, 4)))
  println(opt(None))
  println(char("abc"))
  println(stuck(1).size)
  println(again(List(5)))
