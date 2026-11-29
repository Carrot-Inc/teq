package fix.singletons

object MsObject
case object MsCase
class MsCompanion[A](xs: List[A] = Nil)
object MsCompanion

class MsMembers {
  object N
  def method = None
  val value = None
  lazy val delayed = None
  var variable = None
  final val fixed = None
  val nested = this.N
  def self = N
  def seconds = java.util.concurrent.TimeUnit.SECONDS
  final val fixedSeconds = java.util.concurrent.TimeUnit.SECONDS
  final def finalSeconds = java.util.concurrent.TimeUnit.SECONDS
}

trait MsParent {
  val value: AnyRef
  def method: Option[Int]
}
class MsChild extends MsParent {
  final val value = MsObject
  override def method = None
}

enum MsColor { case Red, Blue }

package object msvalues {
  object Token
}

object MsResults {
  def method = None
  val value = None
  lazy val delayed = None
  var variable = None
  val written: None.type = None
  def option[X](o: Option[X] = None): Option[X] = o
  def list[A](xs: List[A] = Nil): List[A] = xs
  def concrete(o: Option[Int] = None): Option[Int] = o
  def plain = MsObject
  def caseObject = MsCase
  def companion = MsCompanion
  def selected(c: MsMembers) = c.N
  def mk() = new MsMembers
  def projected = mk().N
  def localMethod: AnyRef = { def inner = None; inner }
  def localValue: AnyRef = { val inner = None; inner }
  def lambda = () => None
  val context = (x: Int) ?=> MsObject
  def listed = List(None)
  def some = Some(Nil)
  def mapped = Map(1 -> None)
  def same(c: Boolean) = if c then None else None
  def mixed(c: Boolean) = if c then None else Nil
  inline def inlined = None
  transparent inline def transparentResult = None
  def single[T <: Singleton](x: T, y: T): List[T] = List(x, y)
  val bounded = single(MsObject, MsCase)
  def red = MsColor.Red
  def token = msvalues.Token
  def javaField = java.lang.Integer.MAX_VALUE
  given MsObject.type = MsObject
  val (first, second) = (MsObject, MsCase)
  def generated = for x <- List(1) yield MsObject
  def taking(x: Int) = MsObject
  val eta = taking
  def anonymous: AnyRef = new Object { val member = MsObject }
}
object MsExport {
  export MsResults.plain
}

object MsOpaque { opaque type T = Int }
class MsOuter { val inner = new MsMembers }

object MsMatrix {
  def block = { val x = MsObject; x }
  def defaults(x: Any = MsObject) = x
  def genericDefault[T](x: T = MsObject): T = x

  def id[T](x: T): T = x
  def ref[T <: AnyRef](x: T): T = x
  def single[T <: Singleton](x: T): T = x
  def lower[T >: MsObject.type](x: T): T = x
  val i = id(MsObject)
  val r = ref(MsObject)
  val bounded = single(MsObject)
  val low = lower(MsObject)

  val s = Some(MsObject)
  val opt = Option(MsObject)
  val pair = (MsObject, 1)
  val pairOfObjects = (MsObject, MsObject)
  val list = List(MsObject, MsCompanion)
  def different(c: Boolean) = if c then MsObject else MsCompanion
  def same(c: Boolean) = if c then MsObject else MsObject
  def matched(c: Boolean) = c match { case true => MsObject; case false => MsObject }

  val opaqueCompanion = MsOpaque
  val outer = new MsMembers
  val nested = outer.N
  val container = new MsOuter
  val deep = container.inner.N
  val pkg = fix.singletons.msvalues.`package`
  val none = scala.None
  val nil = Nil
  val empty = EmptyTuple

  def pattern(x: Any) = x match { case y @ MsObject => y; case _ => MsObject }
  val generator = for x <- List(MsObject) yield x
  val anon = new { val x = MsObject }
  def byname[T](x: => T): T = x
  val by = byname(MsObject)
  inline def in = MsObject
  transparent inline def trans = MsObject
  val inCall = in
  val transCall = trans
  given alias: MsObject.type = MsObject
}

object MsBounds {
  def single[T <: Singleton](x: T, y: T): T = x
  val w = single(MsObject, MsCompanion)
}

object MsLocal {
  def f = { object O; val x = O; x }
  def g = { object O; List(O) }
}
