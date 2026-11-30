class `A$` { class B }
@main def probe(): Unit = { val a = new `A$`; println((new a.B).getClass.getName) }
