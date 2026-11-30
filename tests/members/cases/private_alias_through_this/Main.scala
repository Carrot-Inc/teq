class A { private type T = Int }
class B extends A { val unqualified: T = 1; val qualified: this.T = 1 }
