package pc

object Reader:
  def read(): String =
    val c: H = new C(1)
    val d: R = new D(2)
    s"${c.m},${d.m}"
