import scala.compiletime.{summonFrom, constValue}
transparent inline def pick[X]: Int = summonFrom {
  case x: ValueOf[t] if constValue[t] == 1 => 1
  case _ => 2
}
@main def run(): Unit =
  given a: ValueOf[1] = new ValueOf(1)
  given b: ValueOf[1] = new ValueOf(1)
  println(pick[Int])
