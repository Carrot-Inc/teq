package chaininlinereexport

object A:
  private val value = 23
  inline def read: Int = value
