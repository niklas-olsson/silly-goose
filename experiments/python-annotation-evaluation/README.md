# Python annotation evaluation

The module uses postponed annotations. Its raw return annotation is the string
`release_type()`. `typing.get_type_hints()` evaluates that expression and invokes
project code, which creates a class whose name is `never gonna give you up`.
Importing the module or reading `__annotations__` does not perform that evaluation.

This differs from module shadowing, startup files, test discovery, and source
inspection. The activation point is an apparently introspective type-hint API.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```
