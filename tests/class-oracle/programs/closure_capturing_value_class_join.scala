package p55
class V(val n:Int) extends AnyVal
class W(val n:Long) extends AnyVal
object Main:
  def f(b:Boolean): () => Any =
    val x = if b then new V(1) else new W(2L)
    () => x
  def main(args:Array[String]):Unit = println(f(true)().getClass.getName)
