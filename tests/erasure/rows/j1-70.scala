// observe members pj1_70.Probe f
package pj1_70
class Base[A] { def f(xs: A*): List[A] = xs.toList }
class Probe(b: Base[String]) { export b.f }
