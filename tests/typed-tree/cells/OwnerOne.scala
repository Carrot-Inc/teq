// A member by its packages, the review's pair (OwnerTwo is the other half): a.X.f, not b.X.f.
package a { object X { def f: Int = 1 } }
package b { object X { def f: Int = 2 } }
object Main {
  def main(args: Array[String]): Unit = println(a.X.f)
}
