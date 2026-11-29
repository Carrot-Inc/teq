package chaininlineaccess

object Mid:
  inline def read(c: Cell): Int = c.read(5)
