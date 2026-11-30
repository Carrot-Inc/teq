// The scala-library JavaScript platform lacks this java.time implementation.
// java.time.DayOfWeek constants read directly and through Any, including their identity hash.
object Main:
  def check(label: String, v: java.time.DayOfWeek): Unit =
    println(label + " name\t" + (v.name()))
    println(label + " ordinal\t" + (v.ordinal()))
    println(label + " toString\t" + (v.toString))
    println(label + " equals self\t" + (v.equals(v)))
    println(label + " equals first\t" + (v.equals(java.time.DayOfWeek.MONDAY)))
    println(label + " == first\t" + (v == java.time.DayOfWeek.MONDAY))
    println(label + " hashCode==identity\t" + (v.hashCode() == System.identityHashCode(v)))
    println(label + " ##==hashCode\t" + (v.## == v.hashCode()))
    println(label + " valueOf eq\t" + (java.time.DayOfWeek.valueOf(label) eq v))
    println(label + " match first\t" + (v match { case java.time.DayOfWeek.MONDAY => "first"; case _ => "other" }))
    println(label + " Any toString\t" + ((v: Any).toString))
    println(label + " Any ==\t" + ((v: Any) == (v: Any)))
    println(label + " Any hashCode==identity\t" + ((v: Any).hashCode == System.identityHashCode(v)))
  def main(args: Array[String]): Unit =
    println("values\t" + java.time.DayOfWeek.values().map(_.name()).mkString(","))
    check("MONDAY", java.time.DayOfWeek.MONDAY)
    check("TUESDAY", java.time.DayOfWeek.TUESDAY)
    check("WEDNESDAY", java.time.DayOfWeek.WEDNESDAY)
    check("THURSDAY", java.time.DayOfWeek.THURSDAY)
    check("FRIDAY", java.time.DayOfWeek.FRIDAY)
    check("SATURDAY", java.time.DayOfWeek.SATURDAY)
    check("SUNDAY", java.time.DayOfWeek.SUNDAY)
