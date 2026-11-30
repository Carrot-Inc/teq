class Meter(val value: Int) extends AnyVal
trait SelfType:
  def selfClass = this.getClass
trait AbstractType:
  type Element
  def elementClass(x: Element) = x.getClass

object Types:
  def literal = 1.getClass
  def generic[A](x: A) = x.getClass
  def union(x: Int | String) = x.getClass
  def value(x: Meter) = x.getClass
  def cast(x: Any) = x.asInstanceOf[String].getClass
  def intersection(x: Product & Serializable) = x.getClass
  def singleton(x: "hello") = x.getClass

@main def probe(): Unit =
  println(Types.literal.getName)
  println(Types.generic(1).getName)
  println(Types.union("abc").getName)
  println(Types.value(new Meter(5)).getName)
  println(Types.cast("abc").getName)
  println(Types.singleton("hello").getName)
  println(Inferred.results)
