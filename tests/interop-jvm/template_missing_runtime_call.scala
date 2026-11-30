// scalac 3.8.4 reports "Not found: type jvm".

@jvm("rt rtcall missingRuntimeMethod()Ljava/lang/String;")
def message(): String = "seven"

object Main:
  def main(args: Array[String]): Unit = println(message())

// exit: 3
