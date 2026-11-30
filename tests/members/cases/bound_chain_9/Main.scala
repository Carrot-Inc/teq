object Chain {
 type T0 <: String
 type T1 <: T0
 type T2 <: T1
 type T3 <: T2
 type T4 <: T3
 type T5 <: T4
 type T6 <: T5
 type T7 <: T6
 type T8 <: T7
 type T9 <: T8
 def read(x: T9): Int = x.length
}
