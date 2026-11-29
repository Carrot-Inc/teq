package arrayboundedabi

object Api:
  def keep[A <: AnyRef](a: Array[A]): Array[A] = a
