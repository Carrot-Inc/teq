import scala.compiletime.{summonFrom, constValue}
case class Box(x: Int)
object Box:
  def unapply(b: Box): Option[Int] = Some(9)
transparent inline def pick(inline b: Box): Int =
  summonFrom {
    case x: ValueOf[t] if constValue[t] == 0 => ()
    case _ => ()
  }
  inline b match
    case Box(x) => x
@main def run(): Unit = println(pick(Box(3)))
