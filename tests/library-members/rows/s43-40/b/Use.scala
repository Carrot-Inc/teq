package passingoverloads

object Published:
  inline def read(c: Cell): Int = Read(c)
