class C extends scala.collection.mutable.ArrayBuffer[Int]
object Main { def main(args: Array[String]): Unit = { val c = new C; c.addOne(1); println(c.sizeCompare(1)) } }
