class C extends scala.collection.immutable.IndexedSeq[Int] with scala.collection.immutable.StrictOptimizedSeqOps[Int,scala.collection.immutable.IndexedSeq,scala.collection.immutable.IndexedSeq[Int]] { def length: Int = 2; def apply(i: Int): Int = 2 - i }
object Main { def main(args: Array[String]): Unit = { println(new C().sorted.mkString(",")) } }
