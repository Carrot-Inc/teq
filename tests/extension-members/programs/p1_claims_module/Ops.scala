// An extension method of a trait overridden in a class, both in an upstream module: a downstream's call through the
// trait runs the override, whichever compiler built the upstream.
package eoa

trait Ops:
  extension (x: Int) def foo(y: Int): Int = 1
class More extends Ops:
  extension (x: Int) override def foo(y: Int): Int = x + y
