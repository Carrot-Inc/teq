package p
object O { val x: Int = 1; object Inner }
class C {
 import O.*
 val bare: Int = x
 val selected: Int = O.x
 val a: O.Inner.type = O.Inner
 val b: O.Inner.type = p.O.Inner
}
