object Static:
  println("init Static")
  inline def f: Int = { val x: Option[this.type] = None; 1 }
object Opaque:
  println("init Opaque")
  opaque type X = Int
  inline def f: Int = { val x: Option[this.type] = None; 2 }
  def internal: Int = { println("eval internal-this"); this.f }
class Outer:
  println("init Outer")
  object Nested:
    println("init class.Nested")
    inline def f: Int = { val x: Option[this.type] = None; 3 }
trait Host:
  object Nested:
    println("init trait.Nested")
    inline def f: Int = { val x: Option[this.type] = None; 4 }
class HostImpl extends Host
class Base:
  inline def f: Int = { val x: Option[this.type] = None; 6 }
class Derived extends Base:
  println("init Derived")
  def g: Int = { println("eval super"); super.f }
object Conditions:
  def main(args: Array[String]): Unit =
    def rs: Static.type = { println("eval Static"); Static }
    def ro: Opaque.type = { println("eval Opaque"); Opaque }
    println("static=" + rs.f)
    println("opaque=" + ro.f)
    println("internal=" + Opaque.internal)
    val outer = new Outer
    def rc: outer.Nested.type = { println("eval class.Nested"); outer.Nested }
    println("class=" + rc.f)
    val host = new HostImpl
    def rt: host.Nested.type = { println("eval trait.Nested"); host.Nested }
    println("trait=" + rt.f)
    object Local:
      println("init method.Local")
      inline def f: Int = { val x: Option[this.type] = None; 5 }
    def rl: Local.type = { println("eval method.Local"); Local }
    println("method=" + rl.f)
    println("super=" + new Derived().g)
