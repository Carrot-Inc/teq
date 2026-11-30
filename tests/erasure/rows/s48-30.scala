// observe check
package ps48_30
trait H { type X <: String }; class Probe { def f(h:H)(x:h.X) = 1; def f(h:H)(x:String) = 2 }
