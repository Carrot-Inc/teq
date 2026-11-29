class C extends scala.collection.mutable.ArrayBuffer[Int] with scala.collection.mutable.ArrayDequeOps[Int,scala.collection.mutable.ArrayBuffer,scala.collection.mutable.ArrayBuffer[Int]] {
 protected def klone(): scala.collection.mutable.ArrayBuffer[Int] = scala.collection.mutable.ArrayBuffer.from(this)
 protected def ofArray(xs: Array[AnyRef], end: Int): scala.collection.mutable.ArrayBuffer[Int] = scala.collection.mutable.ArrayBuffer.empty[Int]
 protected def start_+(i: Int): Int = i
}
object Main { def main(args: Array[String]): Unit = { val c = new C; c.addOne(1); println(c.sliding(1,1).size) } }
