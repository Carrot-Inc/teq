package lib
object O { val x: Int = 7 }
object Lib {
  import O.*
  inline def f: Int = x
  def ordinary: Int = x
}
