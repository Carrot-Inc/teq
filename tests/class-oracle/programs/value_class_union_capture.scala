package p50
class V(val n: Int) extends AnyVal
class C(private val x: V | V):
  lazy val y: V | V = x
  def f: () => (V | V) = () => y
object Main:
  def f(v: V | V): () => (V | V) =
    var x: V | V = v
    () => { x = new V(41); x }
  def main(args: Array[String]): Unit =
    println(f(new V(40))().n)
    println(new C(new V(42)).f().n)
