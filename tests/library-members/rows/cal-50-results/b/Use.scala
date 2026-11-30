package resultoverloads

import Ops.*

object Use:
  def text(xs: List[String]): String = xs.first
  def number(xs: List[Int]): Int = xs.first
