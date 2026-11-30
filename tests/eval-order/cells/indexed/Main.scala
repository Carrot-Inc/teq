package indexed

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
  class A { var x=1; def apply(i:Int): Int = { e("get", 0); x }; def update(i:Int,v:Int): Unit = { e("set", 0); x=v } }
  val a=new A
  def exercise(): Unit = { a(e("index",0)) += e("value",2); println(a.x) }
  def finalState: String = a.x.toString
}
