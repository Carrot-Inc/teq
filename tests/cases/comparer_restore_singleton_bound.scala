// A comparison's state given back: checks against `Singleton` that follow a type parameter's bound, one bound deep and
// two (`singleton_depth`, deeper for each bound and back after), then checks that hold directly, and twenty bounds
// checks in one body that each follow two bounds: each check's depth is given back, so the last is made at the depth
// of the first (kept, the depths add up past the bound on them and the later checks fail).
def single[T <: Singleton](t: T): T = t
def oneDeep[T <: Singleton](t: T): Singleton = t
def twoDeep[S <: Singleton, T <: S](t: T): Singleton = t
def g[S <: Singleton]: Int = 1
def many[T <: Singleton]: Int =
  def f0[U <: T]: Int = g[U]
  def f1[U <: T]: Int = g[U]
  def f2[U <: T]: Int = g[U]
  def f3[U <: T]: Int = g[U]
  def f4[U <: T]: Int = g[U]
  def f5[U <: T]: Int = g[U]
  def f6[U <: T]: Int = g[U]
  def f7[U <: T]: Int = g[U]
  def f8[U <: T]: Int = g[U]
  def f9[U <: T]: Int = g[U]
  def f10[U <: T]: Int = g[U]
  def f11[U <: T]: Int = g[U]
  def f12[U <: T]: Int = g[U]
  def f13[U <: T]: Int = g[U]
  def f14[U <: T]: Int = g[U]
  def f15[U <: T]: Int = g[U]
  def f16[U <: T]: Int = g[U]
  def f17[U <: T]: Int = g[U]
  def f18[U <: T]: Int = g[U]
  def f19[U <: T]: Int = g[U]
  List(f0, f1, f2, f3, f4, f5, f6, f7, f8, f9, f10, f11, f12, f13, f14, f15, f16, f17, f18, f19).sum

@main def main(): Unit =
  val a: 1 = single(1)
  println(a)
  val s = "lit"
  println(oneDeep(s))
  println(twoDeep[s.type, s.type](s))
  println(single(2))
  println(many[3])
