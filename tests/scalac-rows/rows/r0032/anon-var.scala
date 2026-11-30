import scala.reflect.Selectable.reflectiveSelectable
@main def run(): Unit = { val a = new Selectable { var x: Int = 1 }; println(a.x) }
