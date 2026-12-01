package cr
@main def main(): Unit =
  val viaObject: P = O
  println("object " + viaObject.m)
  println("library " + Make.made().m)
  println(O.show)
  println("trait " + (Make.made(): R).m)
