//> using options -Werror
// teq: --werror
// scalac gives no exhaustivity warning for an open CharSequence scrutinee.
def f(x: CharSequence): Int = x match
  case _: String => 1

@main def run(): Unit = println(f("s"))
