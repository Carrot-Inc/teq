// An object that extends `App` inherits `main`, which is final there: a `main` of its own is refused
// (scalac's E164).
// expect: 5:16: error: error overriding method main in trait App of type (args: Array[String]): Unit;⏎  method main of type (args: Array[String]): Unit cannot override final member method main in trait App
object Test extends App {
  override def main(args: Array[String]): Unit = println("mine")
}
