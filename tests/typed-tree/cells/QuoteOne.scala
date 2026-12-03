// A quote's body, the pair (QuoteTwo is the other half): 1, not 2.
import scala.quoted.*
object Main {
  def q(using Quotes): Expr[Int] = '{ 1 }
  def main(args: Array[String]): Unit = println(20)
}
