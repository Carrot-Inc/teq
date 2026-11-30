trait A { type T <: A; def next: T }
def read(x: A { type T <: A { type T <: x.T } }): x.T = x.next
