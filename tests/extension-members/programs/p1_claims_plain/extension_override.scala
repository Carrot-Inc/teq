// An extension method of a class or a trait is a member like any method: a subclass's override is the one a call
// through the trait runs (scalac dispatches it), in a class, an object, a given instance, an anonymous class, through
// two traits by linearisation, right-associative, with a using clause, called from the trait's own member, and
// implementing an abstract one. A top-level extension, a private one and a local one run as named, which nothing can
// override; a final extension and a member of a final class are found by dispatch; a super call runs its target.
trait Ops:
  extension (x: Int) def foo(y: Int): Int = 1
  extension (x: Int) def +:(y: Int): Int = 1
  extension (x: Int) def withK(using k: Int): Int = 1
  extension (x: Int) final def fixed(y: Int): Int = x * 100 + y
  def go: Int = 3.foo(2)
  def plain: Int = 7

class More extends Ops:
  extension (x: Int) override def foo(y: Int): Int = x + y
  extension (x: Int) override def +:(y: Int): Int = x * 10 + y
  extension (x: Int) override def withK(using k: Int): Int = x + k
  override def plain: Int = super.plain + 1

object Single extends Ops:
  extension (x: Int) override def foo(y: Int): Int = x - y

given Gift: Ops with
  extension (x: Int) override def foo(y: Int): Int = x * y

trait Mid extends Ops:
  extension (x: Int) override def foo(y: Int): Int = x + y + 100
trait Top extends Ops:
  extension (x: Int) override def foo(y: Int): Int = x * y + 200
class Both extends Mid with Top

final class Sealed extends Ops:
  extension (x: Int) override def foo(y: Int): Int = x + y + 1000

trait Abstract:
  extension (x: Int) def bar(y: Int): Int
class Concrete extends Abstract:
  extension (x: Int) def bar(y: Int): Int = x * 3 + y

class Hidden:
  extension (x: Int) private def secret(y: Int): Int = x + y + 10
  def reveal: Int = 3.secret(2)

extension (x: Int) def top(y: Int): Int = x * 1000 + y

object Main:
  def call(o: Ops): Int =
    import o.*
    3.foo(2)
  def main(args: Array[String]): Unit =
    println(call(More()))
    println(call(Single))
    println(call(Gift))
    println(call(new Ops { extension (x: Int) override def foo(y: Int): Int = x + y + 50 }))
    println(call(Both()))
    println(call(Sealed()))
    val o: Ops = More()
    import o.*
    println(3 +: 2)
    given Int = 4
    println(3.withK)
    println(3.fixed(2))
    println(o.go)
    println(o.plain)
    val a: Abstract = Concrete()
    import a.*
    println(3.bar(2))
    println(Hidden().reveal)
    println(3.top(2))
    extension (x: Int) def local(y: Int): Int = x + y + 5
    println(3.local(2))
