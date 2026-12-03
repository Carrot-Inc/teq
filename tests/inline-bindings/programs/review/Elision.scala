object Enclosing:
  println("init Enclosing")
  opaque type X = Int
  object Nested:
    println("init enclosing.Nested")
    inline def f: Int = { val x: Option[this.type] = None; 8 }
object LocalOwner:
  println("init LocalOwner")
  inline def f: Int =
    object Inside:
      println("init Inside")
      def g: Int = { val x: Option[this.type] = None; 9 }
    Inside.g
object Elision:
  def main(args: Array[String]): Unit =
    lazy val r: Enclosing.Nested.type = { println("eval enclosing.Nested"); Enclosing.Nested }
    println("enclosing=" + r.f)
    def local: LocalOwner.type = { println("eval LocalOwner"); LocalOwner }
    println("local-owner=" + local.f)
