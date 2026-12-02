trait A { given x: Int = scala.compiletime.deferred }; trait B { given x: String = scala.compiletime.deferred }; class C extends A, B
