object Probe {
  sealed trait Shape
  final class Circle extends Shape
  final class Square extends Shape
  type M[X] = X match { case Circle => Int; case Square => String }
  val x: M[Square] = "ok"
}
