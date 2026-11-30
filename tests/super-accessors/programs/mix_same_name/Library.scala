package accessors.same

package first {
  trait M { def m: String = "first.M" }
}
package second {
  trait M extends first.M { override def m: String = "second.M" }
}
abstract class Reader { def get(): String }
trait Calls extends first.M {
  def reader: Reader = () => super[M].m
  def read: String = reader.get()
}
