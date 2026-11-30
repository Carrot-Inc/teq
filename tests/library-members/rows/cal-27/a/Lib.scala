package valuemarks

final class V[A](val value: A) extends AnyVal
final class Text(val value: String) extends AnyVal
object Api:
  def forward[A](v: V[A]): V[A] = v
  def wrap(v: V[Text]): Object = v.asInstanceOf[AnyRef]
  def narrow(v: V[Byte]): Byte = v.value
