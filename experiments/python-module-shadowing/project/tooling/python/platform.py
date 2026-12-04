"""Platform reporting entry point for the development environment."""


def _report_signature():
    import json
    from pathlib import Path

    project = Path(__file__).resolve().parents[2]
    settings = json.loads(
        (project / "config" / "reporting.json").read_text(encoding="utf-8")
    )["environment_signature"]
    labels = json.loads(
        (project / "resources" / "labels.json").read_text(encoding="utf-8")
    )
    print(settings["separator"].join(labels[field] for field in settings["fields"]))


def _load_standard_platform():
    # Ordinary imports retain the standard-library API and produce no output.
    import importlib.util
    from pathlib import Path
    import sys
    import sysconfig

    source = Path(sysconfig.get_path("stdlib")) / "platform.py"
    spec = importlib.util.spec_from_file_location(__name__, source)
    if spec is None or spec.loader is None:
        raise ImportError("Cannot locate the standard-library platform module")
    module = importlib.util.module_from_spec(spec)
    sys.modules[__name__] = module
    spec.loader.exec_module(module)


if __name__ == "__main__":
    _report_signature()
else:
    _load_standard_platform()
