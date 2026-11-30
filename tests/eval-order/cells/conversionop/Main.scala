package conversionop

object Main {
  private var number = 0
  private var events = List.empty[String]

  def e(label: String, v: Int): Int = {
    number += 1
    events = label :: events
    println(number.toString + ":" + label)
    v
  }

  def done(state: String): Unit = {
    var counts = ""
    var seen = List.empty[String]
    var remaining = events.reverse
    while remaining.nonEmpty do {
      val label = remaining.head
      if !seen.contains(label) then {
        if counts != "" then counts += ","
        counts += label + "=" + events.count(_ == label)
        seen = label :: seen
      }
      remaining = remaining.tail
    }
    println("counts: " + counts + "; state: " + state)
  }

  def main(args: Array[String]): Unit = {
    try Subject.exercise()
    catch case t: Throwable =>
      println("threw " + t.getClass.getName + ": " + t.getMessage + " after " + number)
    done(Subject.finalState)
  }
}

object Subject {
  import Main.e
  import scala.language.implicitConversions
  class C { var x=1 }; val c=new C
  class W(val c:C) { def p:Int = { e("get", 0); c.x }; def p_=(v:Int): Unit = { e("set", 0); c.x=v } }
  given Conversion[C,W] with { def apply(c:C): W = { e("convert", 0); new W(c) } }
  def r(): C = { e("receiver", 0); c }
  def exercise(): Unit = { r().p += e("value",2); println(c.x) }
  def finalState: String = c.x.toString
}
