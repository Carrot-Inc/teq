package accessors.javadefault

trait T extends J {
  override def f(): String = "T>" + super.f()
}
