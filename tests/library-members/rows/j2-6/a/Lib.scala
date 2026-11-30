package superbridges

abstract class Base[A]:
  def f(x: A): Int
  def f(i: Int): Int = i
abstract class Swapped[A]:
  def f(i: Int): Int = i
  def f(x: A): Int
