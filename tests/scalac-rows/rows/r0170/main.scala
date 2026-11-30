trait R[+T]:
  def value: T
def get[T](x: R[T]): T = x.value
def infer(x: R[AnyRef] & R[String]) = get(x)
@main def run(): Unit =
  val s: String = infer(new R[String] { def value = "ok" })
  println(s)
