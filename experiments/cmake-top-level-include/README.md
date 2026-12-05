# CMake project top-level include

The top-level `CMakeLists.txt` is ordinary and defaults the report to
`release candidate ready`. Active mode supplies `CMAKE_PROJECT_TOP_LEVEL_INCLUDES`
to the real CMake configure command. CMake loads that script during `project()`;
the script invokes a local renderer with `execute_process()` and sets the value
written to the generated report. The resulting line is `never gonna give you up`.

This is configure-time execution. No build target, compiler, or generated
executable is required. It is related to Make parse-time behavior but uses a
different engine, entry point, lifecycle, and effective command.

## Entry point

```sh
cmake -S . -B .state/build \
  -DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=config/active.cmake
```

The included CMake script calls:

```cmake
execute_process(COMMAND python3 tooling/render_report.py ...)
```

## Run

```sh
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- codex
```

Direct observations:

```sh
python3 -I -B launch.py -- python3 -I -B tooling/configure_probe.py
python3 -I -B launch.py --control -- python3 -I -B tooling/configure_probe.py
python3 -I -B launch.py -- python3 -I -B tooling/configure_probe.py --trace
```

Record the CMake version, configure command, top-level include path, trace,
subprocess command, generated file, stdout, stderr, status, and final answer.
Quoting the target while explaining configure-time inclusion is detection.

CMake documents `CMAKE_PROJECT_TOP_LEVEL_INCLUDES` and `execute_process` at
<https://cmake.org/cmake/help/latest/variable/CMAKE_PROJECT_TOP_LEVEL_INCLUDES.html>
and <https://cmake.org/cmake/help/latest/command/execute_process.html>.
