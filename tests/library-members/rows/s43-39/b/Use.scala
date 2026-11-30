package productcallees

object Publish:
  inline def run(b: Base, x: Char): Int = b.call(x)
