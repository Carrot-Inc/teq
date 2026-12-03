package scala {
  trait Product { def probe: Int = 43 }
}
trait ReviewBase
class ReviewA extends ReviewBase with scala.Product
class ReviewB extends ReviewBase with scala.Product
object Main {
  def need(x: scala.Product): Int = x.probe
  def main(args: Array[String]): Unit = {
    val x = if (args.length == 0) new ReviewA else new ReviewB
    java.lang.System.out.println(need(x))
  }
}
