class C
val x = new C
val a1: x.type = x
val a2: a1.type = x
val a3: a2.type = x
val a4: a3.type = x
val a5: a4.type = x
val a6: a5.type = x
val a7: a6.type = x
val a8: a7.type = x
val a9: a8.type = x
val a10: a9.type = x
@main def run(): Unit = println(1)
