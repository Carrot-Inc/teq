import scala.reflect.Selectable.reflectiveSelectable

class Marked:
  override def toString(): String = "Marked.toString"
  override def hashCode(): Int =
    println("Marked.hashCode")
    13

def through(ref: AnyRef { def toString(): String; def hashCode(): Int }): String =
  ref.toString() + ref.hashCode()

@main def probe(): Unit = println(through(new Marked))
