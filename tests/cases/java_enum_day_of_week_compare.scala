// The scala-library JavaScript platform lacks this java.time implementation.
// java.time.DayOfWeek.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.time.DayOfWeek): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.time.DayOfWeek.MONDAY)))
  def main(args: Array[String]): Unit =
    check("MONDAY", java.time.DayOfWeek.MONDAY)
    check("TUESDAY", java.time.DayOfWeek.TUESDAY)
    check("WEDNESDAY", java.time.DayOfWeek.WEDNESDAY)
    check("THURSDAY", java.time.DayOfWeek.THURSDAY)
    check("FRIDAY", java.time.DayOfWeek.FRIDAY)
    check("SATURDAY", java.time.DayOfWeek.SATURDAY)
    check("SUNDAY", java.time.DayOfWeek.SUNDAY)
