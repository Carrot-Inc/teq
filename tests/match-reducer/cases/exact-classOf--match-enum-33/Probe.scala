//> using options -source:3.3
package cells
object Defs:
  class C
  class D
  trait Tr
  type L[X] = List[X]
  val one: Int = 1
  type CR = C { def f: Int }
  trait TC[A]
  object TC:
    def derived[A]: TC[A] = new TC[A] {}
  type TCR[A] = TC[A] { def g: Int }
  type MC[X] = X match { case Int => C }
  type MN[X] = X match { case Int => C & Tr }
  type MR[X] = X match { case Int => C { def f: Int } }
  type MQ[X] = X match { case Int => String; case Long => MC[Int] }
  class D2:
    type U = C
  val d2 = new D2

  class H:
    object In
  val h = new H
  object Obj
  type OT = Obj.type
  type AnyA = Any
  type AnyA2 = AnyA
  type AnyF[X] = Any
  type NothF[X] = Nothing
  type MatchA = Matchable
object Opq:
  opaque type OA = Array[Int]
  opaque type OC = Defs.C
  opaque type OTC[A] = Defs.TC[A]
  opaque type OAny = Any
  def oa: OA = Array(1)
  def oc: OC = new Defs.C
object Cell:
  type Aux[A] = { type Value = A }
  type EnumValue[A <: Enumeration] = A match { case Aux[a] => a }
  def ask[E <: Enumeration: scala.reflect.ClassTag]: Class[?] = classOf[EnumValue[E]]
object Main:
  def main(args: Array[String]): Unit =
    val x = Cell.ask[Enumeration]
    println(x.getName)
