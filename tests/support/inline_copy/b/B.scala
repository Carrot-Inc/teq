// Built against tests/support/inline_copy/p1: its inline body makes an anonymous P with `a` alone.
package pb

object B { inline def mk: pa.P = new pa.P { def a: Int = 1 } }
