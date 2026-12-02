@main def main(): Unit = {
  println("macro " + Show.show)
  println("runtime " + new C().toString)
}
