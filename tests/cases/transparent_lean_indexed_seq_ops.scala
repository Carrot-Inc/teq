trait Base
abstract class A extends Base with scala.collection.IndexedSeqOps[Int, Vector, Vector[Int]]
abstract class B extends Base with scala.collection.IndexedSeqOps[Int, Vector, Vector[Int]]
def choose(flag: Boolean) = if flag then null.asInstanceOf[A] else null.asInstanceOf[B]
def pick(x: Base): String = "base"
@annotation.targetName("pickOps") def pick(x: Base & scala.collection.IndexedSeqOps[Int, Vector, Vector[Int]]): String = "ops"
@main def main(): Unit = println(pick(choose(true)))
