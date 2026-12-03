import scala.annotation.{nowarn as quiet}
object O { @deprecated("old", "1") def f = 1; @quiet("cat=deprecation") def g = f }
