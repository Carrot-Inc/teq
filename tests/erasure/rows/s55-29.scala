// observe check
package ps55_29
trait B; class X extends B; class Y extends B
trait A { def f(x: X | Y): String }; trait D { def f(x: B): String }
def use(a: A & D, x: X) = a.f(x)
