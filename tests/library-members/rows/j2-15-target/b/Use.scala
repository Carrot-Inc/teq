package binarytypeparams

class Mixed extends Base:
  @scala.annotation.targetName("erased") override def pair[A, B](x: A): String = "pair"
object Use:
  def both(b: Base): String = b.pair[String, Int]("test") + b.single[Int]("text")
