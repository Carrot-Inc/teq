trait A { val b: B; type T = b.T }
trait B { val a: A; type T = a.T }
def read(a: A)(x: a.T): a.T = x
