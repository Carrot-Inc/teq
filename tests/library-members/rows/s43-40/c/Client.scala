package passingoverloads

object Use:
  def run(make: () => Cell): Int = Published.read(make())
