package valuemarks

object Use:
  def read(t: Text): String = Api.forward(new V(t)).value.value
  def boxed(s: String): Object = Api.wrap(new V(new Text(s)))
  def widen(x: Any): Long = Api.narrow(x.asInstanceOf[V[Byte]]).toLong
