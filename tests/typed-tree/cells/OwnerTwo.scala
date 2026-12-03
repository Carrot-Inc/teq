// A member by its packages, the review's pair (OwnerOne is the other half): b.X.f, not a.X.f.
package a { object X { def f: Int = 1 } }
package b { object X { def f: Int = 2 } }
object Main {
  def main(args: Array[String]): Unit = println(b.X.f)
}
