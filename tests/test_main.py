import logging
from types import SimpleNamespace

from conda_pypi.main import notify_conda_pypi_tip, run_conda_cli, run_conda_install


def test_run_conda_cli(mocker):
    mock = mocker.patch("conda_pypi.main.main_subshell")

    args = ["install", "--prefix", "/path/to/prefix"]
    run_conda_cli(*args)

    # Ensure conda module is called
    mock.assert_called_once_with(*args)


def test_run_conda_install_basic(mocker):
    mock = mocker.patch("conda_pypi.main.run_conda_cli")

    run_conda_install(
        prefix="idontexist",
        specs=[
            "numpy",
        ],
    )

    # Ensure conda module is called
    mock.assert_called_once_with("install", "--prefix", "idontexist", "numpy")


def test_run_conda_install(mocker):
    mock = mocker.patch("conda_pypi.main.run_conda_cli")

    run_conda_install(
        prefix="idontexist",
        specs=["numpy", "scipy"],
        dry_run=True,
        quiet=True,
        verbosity=2,
        force_reinstall=True,
        yes=True,
        json=True,
        channels=["mychannel", "abc"],
        override_channels=True,
    )

    # Ensure conda module is called
    mock.assert_called_once_with(
        "install",
        "--prefix",
        "idontexist",
        "--dry-run",
        "--quiet",
        "-vv",
        "--force-reinstall",
        "--yes",
        "--json",
        "--channel",
        "mychannel",
        "--channel",
        "abc",
        "--override-channels",
        "numpy",
        "scipy",
    )


def test_ensure_correct_warning_message_link(caplog, monkeypatch, tmp_path):
    """
    Ensure the warning message contains the correct link
    """
    # conda's logging setup (run by earlier CLI-driven tests) sets propagate=False
    # on the "conda" logger, which would keep records from reaching caplog's
    # root-logger handler.
    monkeypatch.setattr(logging.getLogger("conda"), "propagate", True)
    caplog.set_level(logging.WARNING)
    links = [SimpleNamespace(name="pip")]
    unlinks = []
    link_name = "https://docs.conda.io/projects/conda/en/stable/user-guide/conda-pypi.html"

    notify_conda_pypi_tip(tmp_path, link_precs=links, unlink_precs=unlinks)

    assert len(caplog.records) == 1
    assert link_name in caplog.records[0].msg
