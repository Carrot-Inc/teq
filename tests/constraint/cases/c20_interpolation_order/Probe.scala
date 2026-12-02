class Tr[+V,+O <: V]
object Main {
 extension [V,O <: V](t: Tr[V,O]) def same: Tr[V,O] = t
 def wrap[V,O <: V](t: Tr[V,O]) = t.same
 val y = wrap(new Tr[Any,String])
 summon[y.type <:< Tr[Any,String]]
}
