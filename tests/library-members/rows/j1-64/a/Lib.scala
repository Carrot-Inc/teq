package forwarded

import scala.annotation.targetName

trait Base:
  @targetName("forwarded$Base$$literal") def ordinary(i: Int): Int = i
  protected def same(s: String): Int = s.length
  def same(i: Int): Int = i

trait Public:
  def choose(s: String): Int = s.length
trait Protected:
  protected def choose(i: Int): Int = i
