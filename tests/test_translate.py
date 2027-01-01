"""Tests for conda_pypi.translate module."""

import logging

import pytest
from conda.auxlib.ish import dals
from conda.exceptions import ArgumentError

from conda_pypi import __version__
from conda_pypi.translate import (
    CondaMetadata,
    FileDistribution,
    build_number_from_build_tag,
    requires_to_conda,
    validate_name_mapping_format,
)


def test_validate_name_mapping_format_valid():
    """Test that valid mapping format passes validation."""
    valid_mapping = {
        "requests": {
            "pypi_name": "requests",
            "conda_name": "requests",
            "import_name": "requests",
            "mapping_source": "regro-bot",
        },
        "numpy": {
            "conda_name": "numpy",
        },
    }
    # Should not raise
    validate_name_mapping_format(valid_mapping)


def test_validate_name_mapping_format_empty():
    """Test that empty dict is allowed."""
    # Should not raise
    validate_name_mapping_format({})


def test_validate_name_mapping_format_not_dict():
    """Test that non-dict raises ArgumentError."""
    with pytest.raises(ArgumentError, match="must be a dictionary"):
        validate_name_mapping_format([])

    with pytest.raises(ArgumentError, match="must be a dictionary"):
        validate_name_mapping_format("not a dict")

    with pytest.raises(ArgumentError, match="must be a dictionary"):
        validate_name_mapping_format(None)

    # Test that objects without .items() method raise ArgumentError
    class NoItems:
        pass

    with pytest.raises(ArgumentError, match="must be a dictionary"):
        validate_name_mapping_format(NoItems())


def test_validate_name_mapping_format_non_string_key():
    """Test that non-string keys raise ArgumentError."""
    with pytest.raises(ArgumentError, match="keys must be strings"):
        validate_name_mapping_format({123: {"conda_name": "test"}})

    with pytest.raises(ArgumentError, match="keys must be strings"):
        validate_name_mapping_format({None: {"conda_name": "test"}})


def test_validate_name_mapping_format_non_dict_value():
    """Test that non-dict values raise ArgumentError."""
    with pytest.raises(ArgumentError, match="must be dictionaries"):
        validate_name_mapping_format({"requests": "not a dict"})

    with pytest.raises(ArgumentError, match="must be dictionaries"):
        validate_name_mapping_format({"requests": []})


def test_validate_name_mapping_format_missing_conda_name():
    """Test that missing conda_name key raises ArgumentError."""
    with pytest.raises(ArgumentError, match="missing required key 'conda_name'"):
        validate_name_mapping_format({"requests": {"pypi_name": "requests"}})

    with pytest.raises(ArgumentError, match="missing required key 'conda_name'"):
        validate_name_mapping_format({"requests": {}})


def test_validate_name_mapping_format_non_string_conda_name():
    """Test that non-string conda_name raises ArgumentError."""
    with pytest.raises(ArgumentError, match="invalid 'conda_name' type"):
        validate_name_mapping_format({"requests": {"conda_name": 123}})

    with pytest.raises(ArgumentError, match="invalid 'conda_name' type"):
        validate_name_mapping_format({"requests": {"conda_name": None}})

    with pytest.raises(ArgumentError, match="invalid 'conda_name' type"):
        validate_name_mapping_format({"requests": {"conda_name": []}})


def test_validate_name_mapping_format_multiple_errors():
    """Test that validation catches first error."""
    # First error: non-string key
    with pytest.raises(ArgumentError, match="keys must be strings"):
        validate_name_mapping_format(
            {123: {"conda_name": "test"}, "valid": {"conda_name": "test"}}
        )


def test_requires_to_conda_marker_without_extra_omitted_from_depends():
    """Wheel path matches main: non-extra PEP 508 markers are not added to depends."""
    requires, extras = requires_to_conda(
        ['typing-extensions>=4; python_version < "3.9"'],
    )
    assert not extras
    assert requires == []


def test_requires_to_conda_unmapped_dotted_name_preserves_dots():
    """Unmapped PyPI names with dots must not be turned into canonical hyphen form."""
    requires, extras = requires_to_conda(["jaraco.tidelift>=1"])
    assert not extras
    assert requires[0] == "jaraco.tidelift>=1"


def test_requires_to_conda_omits_pep508_dependency_extras_for_rattler():
    """PEP 508 optional dependency extras are omitted from depends on the convert path."""
    requires, extras_map = requires_to_conda(
        ["httpx[cli,http2]>=0.24.0", 'requests[socks]>=2.0; extra == "dev"'],
    )
    assert requires == ["httpx>=0.24.0"]
    assert "dev" in extras_map
    assert extras_map["dev"] == ["requests>=2.0"]


def test_requires_to_conda_marker_extra_and_platform():
    """Extras go to extras map; platform markers are omitted from depends (no [when=…])."""
    requires, extras = requires_to_conda(
        [
            'requests>=2; extra == "dev"',
            'colorama>=0.4; sys_platform == "win32"',
        ],
    )
    assert "dev" in extras
    assert any(x.startswith("requests>=") for x in extras["dev"])
    assert requires == []


def test_requires_to_conda_excludes_upper_bound_prereleases():
    """Test that ``a0`` appended to < requirements that are not pre-releases"""
    requires, _ = requires_to_conda(
        ["httpx<=3.12", "pytorch<3.12.0rc1", "requests>=2,<3.12.0"],
    )
    assert requires == ["httpx<=3.12", "pytorch<3.12.0rc1", "requests<3.12.0a0,>=2"]


def test_requires_to_conda_converts_compatible_releases():
    """Test that ``~=`` is converted to ``<`` and ``>=`` specifiers"""
    requires, _ = requires_to_conda(
        ["httpx<=3.12", "pytorch<3.12.0rc1", "requests~=3.12.0"],
    )
    assert requires == ["httpx<=3.12", "pytorch<3.12.0rc1", "requests<3.13.0a0,>=3.12.0"]


class _EntryPointDistribution(FileDistribution):
    """FileDistribution that also serves an ``entry_points.txt``.

    ``FileDistribution.read_text`` only answers for ``METADATA``, so
    ``distribution.entry_points`` is otherwise always empty.
    """

    def __init__(self, raw_text, entry_points_txt):
        super().__init__(raw_text)
        self.entry_points_txt = entry_points_txt

    def read_text(self, filename: str):
        if filename == "entry_points.txt":
            return self.entry_points_txt
        return super().read_text(filename)


def _distribution(project_urls=(), description=None, requires_python=None, console_scripts=None):
    """Build a FileDistribution with the given Project-URL labels."""
    header = [
        "Metadata-Version: 2.1\n",
        "Name: demo\n",
        "Version: 1.0.0\n",
        "Summary: short summary\n",
    ]
    if requires_python is not None:
        header.append(f"Requires-Python:  {requires_python}\n")
    if description is not None:
        header.append("Description: " + description.replace("\n", "\n        ") + "\n")
    urls = "".join(f"Project-URL: {label}, {url}\n" for label, url in project_urls)
    metadata = "".join(header) + urls + "\n"
    if console_scripts is None:
        return FileDistribution(metadata)
    body = "".join(f"{name} = {value}\n" for name, value in console_scripts.items())
    return _EntryPointDistribution(metadata, f"[console_scripts]\n{body}")


@pytest.mark.parametrize(
    ("label", "field", "url"),
    [
        ("Homepage", "home", "https://example.com/"),
        ("Home", "home", "https://example.com/"),
        ("HOMEPAGE", "home", "https://example.com/"),
        ("Source", "dev_url", "https://github.com/example/demo"),
        ("Repository", "dev_url", "https://github.com/example/demo"),
        ("Documentation", "doc_url", "https://demo.readthedocs.io"),
        ("Docs", "doc_url", "https://demo.readthedocs.io"),
    ],
)
def test_about_url_fields_from_project_url_labels(label, field, url):
    dist = _distribution(project_urls=[(label, url)])
    about = CondaMetadata.from_distribution(dist).about
    assert about[field] == url


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Demo project.\n\n## Changelog\n\n- 1.0.0: initial release\n", "Demo project."),
        ("Demo project.\n# Heading\nMore text.\n", "Demo project."),
        ("Demo project.\nHeading\n---\nMore text.\n", "Demo project."),
        ("One line of prose.", "One line of prose."),
    ],
)
def test_about_description_is_shortened(description, expected):
    dist = _distribution(description=description)
    about = CondaMetadata.from_distribution(dist).about
    assert about["description"] == expected


def test_about_channels_recorded_when_passed():
    """Channels passed to from_distribution land in about.channels."""
    dist = _distribution()
    about = CondaMetadata.from_distribution(dist, channels=("conda-forge", "bioconda")).about
    assert about["channels"] == ["conda-forge", "bioconda"]


def test_about_channels_omitted_when_empty():
    """No channels means about.channels is absent (CEP 34 allows it)."""
    dist = _distribution()
    about = CondaMetadata.from_distribution(dist).about
    assert "channels" not in about


def test_about_extra_recipe_records_name_version_build():
    """about.extra.recipe carries name/version/build for provenance."""
    dist = _distribution()
    about = CondaMetadata.from_distribution(dist).about
    assert about["extra"]["recipe"]["name"] == "demo"
    assert about["extra"]["recipe"]["version"] == "1.0.0"
    assert about["extra"]["recipe"]["build"] == "pypi_0"


def test_from_distribution_canonicalizes_version():
    dist = FileDistribution(
        dals(
            """
            Metadata-Version: 2.1
            Name: demo
            Version: 0.1.0-beta.33

            """
        )
    )
    metadata = CondaMetadata.from_distribution(dist)
    assert metadata.package_record.version == "0.1.0b33"
    assert metadata.package_record.stem == "demo-0.1.0b33-pypi_0"
    assert metadata.about["extra"]["recipe"]["version"] == "0.1.0b33"


def test_about_extra_generator_records_conda_pypi_version():
    """about.extra.generator records 'conda-pypi' and its version."""
    dist = _distribution()
    about = CondaMetadata.from_distribution(dist).about
    assert about["extra"]["generator"] == "conda-pypi"
    assert about["extra"]["generator_version"] == __version__


def test_to_index_json_uses_extra_depends_key():
    """PackageRecord.to_index_json must serialize extras under extra_depends (CEP 44)."""
    from conda_pypi.translate import PackageRecord

    record = PackageRecord(
        name="demo",
        version="1.0.0",
        subdir="noarch",
        depends=["requests"],
        extras={"security": ["pyopenssl"]},
    )
    index_json = record.to_index_json()
    assert index_json["extra_depends"] == {"security": ["pyopenssl"]}
    assert "extras" not in index_json


def test_invalid_requires_python_filtered(caplog):
    """Ensure warnings are logged for malformed python requires"""
    dist = _distribution(requires_python=">='2.7'")
    with caplog.at_level(logging.WARNING):
        metadata = CondaMetadata.from_distribution(dist)
    assert metadata.package_record.depends[0] == "python"
    assert "invalid Requires-Python" in caplog.text


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # Legacy setuptools extras suffix must not reach info/link.json: conda's
        # noarch entry-point parser rejects it at link time. Real-world cases:
        # mcp 1.27.2 and google-auth-oauthlib 1.4.0.
        ("mcp.cli:app [cli]", "demo-script = mcp.cli:app"),
        ("pkg.tool.__main__:main [tool]", "demo-script = pkg.tool.__main__:main"),
        ("pkg.mod:func [a,b]", "demo-script = pkg.mod:func"),
        # No extras: unchanged.
        ("pkg.mod:func", "demo-script = pkg.mod:func"),
    ],
)
def test_console_scripts_drop_entry_point_extras(value, expected):
    """Entry-point extras are parsed and dropped rather than passed through."""
    dist = _distribution(console_scripts={"demo-script": value})
    assert CondaMetadata.from_distribution(dist).console_scripts == [expected]


def test_link_json_entry_points_are_parseable_by_conda():
    """The emitted link.json entry point survives conda's own parser."""
    from conda.common.path.python import parse_entry_point_def

    dist = _distribution(console_scripts={"demo-script": "pkg.cli:app [cli]"})
    link_json = CondaMetadata.from_distribution(dist).link_json()
    for entry_point in link_json["noarch"]["entry_points"]:
        # Raises ValueError for "app [cli]" before this fix.
        command, module, func = parse_entry_point_def(entry_point)
        assert (command, module, func) == ("demo-script", "pkg.cli", "app")


@pytest.mark.parametrize(
    ("build_tag", "expected"),
    [
        (None, 0),
        ("1", 1),
        ("1dev", 1),
        ("7ks", 7),
    ],
)
def test_build_number_from_build_tag(build_tag: str | None, expected: int):
    """Use the leading digits of a wheel build tag; default to 0."""
    assert build_number_from_build_tag(build_tag) == expected
