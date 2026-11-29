class C extends scala.collection.Seq[Int] { def iterator: Iterator[Int] = Iterator(1); def length: Int = 1; def apply(i: Int): Int = 1 }
object Main { def main(args: Array[String]): Unit = { println(new C().sizeCompare(List(1))); println(new C().concat(List(2)).size) } }
