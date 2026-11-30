object Main {
  def make(x: AnyRef): Any => Boolean = y => y.isInstanceOf[x.type]
  def main(args: Array[String]): Unit = {
    val x = new Object
    val f = make(x)
    println(f(x))
    println(f(new Object))
  }
}
