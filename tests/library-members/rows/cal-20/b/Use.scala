package genericvalue

object Use:
  def read(v: V[String]): Object = Api.asObject(Api.keep(v))
  def open(x: Any): String = x.asInstanceOf[V[String]].value
