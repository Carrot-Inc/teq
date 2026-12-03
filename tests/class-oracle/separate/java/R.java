package j; import java.lang.annotation.*;
@Retention(RetentionPolicy.RUNTIME) @Repeatable(Rs.class) @Target(ElementType.TYPE)
public @interface R { int value(); }

