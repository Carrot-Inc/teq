class Base(x: Int = { println("base"); 0 })
class Child(val x: Int) extends Base()
inline def read(inline c: Child): Int = c.x
@main def probe(): Unit = println(read(new Child(7)))
