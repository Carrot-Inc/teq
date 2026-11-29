class C extends probe.A with probe.T
object Main {
  def main(args: Array[String]): Unit = {
    println(new C().both)
    println(new probe.B().both)
  }
}
