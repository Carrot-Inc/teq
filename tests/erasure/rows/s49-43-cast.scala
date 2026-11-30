// observe js ps49_43_cast.Main
package ps49_43_cast

trait H { type T }
class Probe(val h: H) {
  def cast(x: Any): Any = x.asInstanceOf[Array[h.T @unchecked]]
}

object Main {
  def main(args: Array[String]): Unit = {
    val p = new Probe(new H { type T = Int })
    def test(x: Any): Unit = {
      try println(p.cast(x).asInstanceOf[AnyRef] eq x.asInstanceOf[AnyRef])
      catch { case _: ClassCastException => println("cast failed") }
    }
    test(Array(7))
    test("wrong")
  }
}
