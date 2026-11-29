package contextresultbridge

object Use:
  def main(args: Array[String]): Unit =
    val d = new CD
    println(d.c(using 7))
    val t: CT = d
    println(t.c(using 8))
