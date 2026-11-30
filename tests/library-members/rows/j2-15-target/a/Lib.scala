package binarytypeparams

import scala.annotation.targetName

trait Base:
  @targetName("erased") def pair[A, B](x: A): String = x.toString
  @targetName("erased") def single[A](x: String): String = x
