class C extends scala.collection.immutable.IndexedSeq[Int] { def length: Int = 2; def apply(i: Int): Int = i + 1 }
object Main { def main(args: Array[String]): Unit = { println(new C().sameElements(List(1,2))); println(new C().canEqual(List(1,2))) } }
