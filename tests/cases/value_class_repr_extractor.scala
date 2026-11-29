case class C(x: Any) extends AnyVal
case class H(c: C)
object Main:
  def nested(h: H): Any = h match
    case H(C(x)) => x
  def boxed(a: Any): Any = a match
    case C(x) => x
    case _ => "miss"
  def main(args: Array[String]): Unit =
    println(nested(H(C("field"))))
    println(boxed(C("boxed")))
