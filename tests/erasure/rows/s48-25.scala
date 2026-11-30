// observe jvm ps48_25.Main
package ps48_25
class Probe extends JavaVarargs { def f(xs: Seq[Int]): Int = 2 }
object Main {
  def main(args: Array[String]): Unit = {
    val p = new Probe
    val javaView: JavaVarargs = p
    println(javaView.f(1, 2, 3))
    println(p.f(Seq(1)))
  }
}
