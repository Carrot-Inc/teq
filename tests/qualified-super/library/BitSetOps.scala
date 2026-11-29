class C extends scala.collection.mutable.BitSet
object Main { def main(args: Array[String]): Unit = { val c = new C; c.addOne(2); println(c.concat(List(3)).size); println(c.max(Ordering.Int.reverse)) } }
