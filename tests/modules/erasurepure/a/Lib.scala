package tags.erasurepure

import scala.caps.Pure

trait Tag

class Lib:
  def left(x: Pure & Tag): Int = 1
  def right(x: Tag & Pure): Int = 2
