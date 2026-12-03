// A retained inline body, the review's pair (RetainedOne is the other half): x + 2, not x + 1.
object Main {
 inline def retained(x: Int): Int = x + 2
 def main(args: Array[String]): Unit = println(20)
}
