// A method's default argument is a plain inline call. Its getter is first needed by another file's call, inside
// that file's expansion, which a macro of the run gives up and types again: the default's call stays its own file's
// and is expanded there.
// The files' names are part of the program: the phase walks them in their paths' order.
package rounds

object Reads:
  val first: Int = Sizes.sized(Array(1, 2, 3))
  val second: Int = Fixing.answer
  val third: Int = Sizes.sized(Array(1, 2, 3, 4))
