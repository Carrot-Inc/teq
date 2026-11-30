import scala.language.dynamics
class D extends Dynamic:
  def selectDynamic(name: String): Int = 7
@main def test(): Unit =
  val d = new D().asInstanceOf[D { val x: Int }]
  println(d.x)
