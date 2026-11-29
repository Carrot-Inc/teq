package chaininlineprivate

final class Mid(cell: Cell):
  private def doubled: Int = cell.n * 2
  inline def read: Int = doubled
