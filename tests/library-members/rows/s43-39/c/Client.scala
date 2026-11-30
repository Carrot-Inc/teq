package productcallees

object Use:
  def apply(make: () => Derived): Int = Publish.run(make(), 'x')
