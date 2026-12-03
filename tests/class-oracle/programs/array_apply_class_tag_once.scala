package p48
object Main:
  var count = 0
  def tag: scala.reflect.ClassTag[Int] = { count += 1; scala.reflect.ClassTag.Int }
  def main(args: Array[String]): Unit =
    println(Array.apply[Int](1,2)(using tag).length)
    println(count)
