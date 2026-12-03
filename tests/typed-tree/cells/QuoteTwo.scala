// A quote's body, the pair (QuoteOne is the other half): 2, not 1.
import scala.quoted.*
object Main {
  def q(using Quotes): Expr[Int] = '{ 2 }
  def main(args: Array[String]): Unit = println(20)
}
