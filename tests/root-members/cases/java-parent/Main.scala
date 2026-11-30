trait Decorate:
  override def toString(): String = "Decorate:" + super.toString()
class Child extends Parent with Decorate

def text(s: String): String = if s.startsWith("Decorate:Child@") then "Decorate:Child@" else s

@main def probe(): Unit =
  val child = new Child
  println(text(child.toString()))
  println(child.equals(new Object))
  val receiver: View = child
  println(text(receiver.toString()))
  println(receiver.hashCode() == 17)
