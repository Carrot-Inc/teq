def cast(value: Any): String = value.`$asInstanceOf$`[String]

@main def probe(): Unit = println(cast("internal cast"))
