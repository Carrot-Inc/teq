// observe js ps49_39.Main
package ps49_39
trait P {
  type A0 <: String
  type A1 <: A0
  type A2 <: A1
  type A3 <: A2
  type A4 <: A3
  type A5 <: A4
  type A6 <: A5
  type A7 <: A6
  type A8 <: A7
  type A9 <: A8
  type A10 <: A9
  type A11 <: A10
  type A12 <: A11
  type A13 <: A12
  type A14 <: A13
  type A15 <: A14
  type A16 <: A15
  type A17 <: A16
  type A18 <: A17
  type A19 <: A18
  type A20 <: A19
  type A21 <: A20
  type A22 <: A21
  type A23 <: A22
  type A24 <: A23
  type A25 <: A24
  type A26 <: A25
  type A27 <: A26
  type A28 <: A27
  type A29 <: A28
  type A30 <: A29
  type A31 <: A30
  type A32 <: A31
  type A33 <: A32
  type A34 <: A33
  def cast(x: Any): A34 = x.asInstanceOf[A34]
}
object Main extends P {
  def main(args: Array[String]): Unit =
    try { cast(42); println("accepted") }
    catch { case _: ClassCastException => println("cast failed") }
}
