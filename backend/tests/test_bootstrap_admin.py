import pytest

from app import bootstrap_admin


@pytest.mark.parametrize("passwords", [("short", "short"), ("long-enough-password", "different-password")])
def test_bootstrap_cli_does_not_disclose_invalid_password(monkeypatch, capsys, passwords):
    monkeypatch.setattr("sys.argv", ["bootstrap_admin", "--email", "admin@astanait.edu.kz", "--name", "Admin"])
    values = iter(passwords)
    monkeypatch.setattr(bootstrap_admin, "getpass", lambda prompt: next(values))
    with pytest.raises(SystemExit) as result:
        bootstrap_admin.main()
    assert result.value.code == 2
    output = capsys.readouterr()
    assert all(password not in output.out + output.err for password in passwords)


def test_bootstrap_cli_uses_validated_details(monkeypatch):
    monkeypatch.setattr("sys.argv", ["bootstrap_admin", "--email", "ADMIN@ASTANAIT.EDU.KZ", "--name", "Admin"])
    monkeypatch.setattr(bootstrap_admin, "getpass", lambda prompt: "long-enough-password")
    received = []

    async def run(data):
        received.append(data)

    monkeypatch.setattr(bootstrap_admin, "run_bootstrap", run)
    bootstrap_admin.main()
    assert len(received) == 1
    assert received[0].email == "admin@astanait.edu.kz"
