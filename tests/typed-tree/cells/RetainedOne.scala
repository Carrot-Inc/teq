// A retained inline body, the review's pair (RetainedTwo is the other half): x + 1, not x + 2.
object Main {
 inline def retained(x: Int): Int = x + 1
 def main(args: Array[String]): Unit = println(20)
}
