class A { private type T = Int }
class B extends A { val unqualified: T = 1; def qualified(b: B): b.T = 1 }
