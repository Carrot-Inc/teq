package chaininlineaccess

final class Cell(val start: Int):
  private def plus(i: Int): Int = start + i
  inline def read(i: Int): Int = plus(i)
