package renamedvalue

object Use:
  def box(w: W): Any = w
  def open(x: Any): W = x.asInstanceOf[W]
  def read(x: Any): Int = x.asInstanceOf[W].n
