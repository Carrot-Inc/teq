trait Base { def f: Int = 1 }; class F(f: String) extends Base; trait C extends Base { self: F => val g: Int = f }
