package cgln

// A local class's constructor getter returns what its default was inferred as (`Namer.inferredResultType`): `Null`
// for `x: A = null` with `A >: Null`, so scalac's descriptor is `()Lscala/runtime/Null$;`. teq keeps no completion
// record for a local class's getters and writes the parameter's `Object` (its call site alike): members.txt names
// scalac's descriptor, and the check is listed as failing.
object Lib:
  val tag = "ok"
  def local(n: Int): Any =
    class L[A >: Null](val x: A = null) { def m = n }
    new L[String]().x
