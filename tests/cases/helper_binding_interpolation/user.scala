package scala.runtime

def interpolateS(context: StringContext, args: Seq[Any]): String =
  println("user interpolateS")
  ""

def interpolateRaw(context: StringContext, args: Seq[Any]): String =
  println("user interpolateRaw")
  ""
