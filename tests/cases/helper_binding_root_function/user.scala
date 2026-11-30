package scala

trait Function1[-A, +B]:
  def apply(x: A): B

final class Suffix extends Function1[String, String]:
  def apply(x: String): String = x + "!"
