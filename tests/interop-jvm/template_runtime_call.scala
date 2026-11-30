// scalac 3.8.4 reports "Not found: type jvm".

@jvm("rt $0 $1:C rtcall stripMarginOf(Ljava/lang/String;C)Ljava/lang/String;")
def trimMargin(s: String, marker: Char): String = s.stripMargin(marker)

object Main:
  def main(args: Array[String]): Unit = println(trimMargin("|seven", '|'))
