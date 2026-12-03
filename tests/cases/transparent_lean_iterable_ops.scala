trait Base
abstract class A extends Base with scala.collection.IterableOps[Int, List, List[Int]]
abstract class B extends Base with scala.collection.IterableOps[Int, List, List[Int]]
def choose(flag: Boolean) = if flag then null.asInstanceOf[A] else null.asInstanceOf[B]
def pick(x: Base): String = "base"
@annotation.targetName("pickOps") def pick(x: Base & scala.collection.IterableOps[Int, List, List[Int]]): String = "ops"
@main def main(): Unit = println(pick(choose(true)))
