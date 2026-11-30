trait HasName { val name: String }
object X extends HasName { final val name = "x" }
class Y extends HasName { final val name = "y" }
def show(h: HasName): String = h.name
@main def main(): Unit = { println(show(X)); println(show(new Y)) }
