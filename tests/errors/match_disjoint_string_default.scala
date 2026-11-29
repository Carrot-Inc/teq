// teq: --target jvm --werror
// A CharSequence case covers a String scrutinee except for null.
def f(x: String): Int = x match
  case _: CharSequence => 1
  case _ => 0
// scalac E121 at 5:7: Unreachable case except for null (if this is intentional, consider writing case null => instead).
// expect: 5:8: warning: Unreachable case except for null (if this is intentional, consider writing case null => instead).
// expect: 1 warning found, errors under --werror
