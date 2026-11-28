object Client { class I { def g = ilocal.Lib.f } }
@main def run(): Unit = println((new Client.I).g)
