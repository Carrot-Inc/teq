trait A { self => type T <: A { type T <: self.T }; def next: T }
def read(x: A): x.T = x.next
