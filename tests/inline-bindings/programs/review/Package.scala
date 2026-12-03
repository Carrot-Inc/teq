package object pkgprobe:
  println("init package")
  inline def f: Int = { val x: Option[this.type] = None; 7 }
object PackageProbe:
  def main(args: Array[String]): Unit =
    def r: pkgprobe.`package`.type = { println("eval package"); pkgprobe.`package` }
    println("package=" + r.f)
