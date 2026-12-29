from lexis import __version__


def test_version_is_semver() -> None:
    assert __version__ == "0.1.0"
