import scala.compiletime.{summonFrom, constValue}
transparent inline def pick[X]: Int = summonFrom {
  case x: ValueOf[t] if constValue[t] == 1 => 1
  case _ => 2
}
@main def run(): Unit =
  given ValueOf[2] = new ValueOf(2)
  println(pick[Int])
