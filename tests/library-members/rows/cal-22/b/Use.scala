package privatevalue

object Use:
  def box(w: W): Any = w
  def open(x: Any): W = x.asInstanceOf[W]
  def read(w: W): Int = w.read
