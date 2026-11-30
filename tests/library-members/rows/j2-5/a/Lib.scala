package inheritedoverloads

trait T[A]:
  def f(x: A): Int
class A:
  def f(s: String): Int = s.length
  def f(i: Int): Int = i
class B:
  def f(i: Int): Int = i
  def f(s: String): Int = s.length
