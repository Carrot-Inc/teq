// a value a JavaScript module exports, imported by its name, read by a method
import scala.scalajs.js
import scala.scalajs.js.annotation.JSImport

@js.native
@JSImport("data:text/javascript,export const greeting = 'hi'", "greeting")
val greeting: String = js.native

object Reader {
  def read(): String = greeting
}
