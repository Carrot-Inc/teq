class C extends scala.collection.AbstractSeq[Int] { def iterator: Iterator[Int] = Iterator(1); def length: Int = 1; def apply(i: Int): Int = 1 }
object Main { def main(args: Array[String]): Unit = { println(new C().sizeCompare(1)) } }
