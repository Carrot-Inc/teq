package accessors.mix

trait M { def m: String = "M" }
trait Other extends M { override def m: String = "Other" }
abstract class Reader { def get(): String }
trait Calls extends M {
  def reader: Reader = () => super[M].m
  def read: String = reader.get()
}
