import pytest
import check_scan


@pytest.mark.parametrize("data", [{}, {"Results": []}, {"Results": [{"Target": "requirements.txt", "Secrets": [{}]}]},
                                  {"Results": [{"Target": "requirements.txt", "Vulnerabilities": [{"Severity": "HIGH"}]}]}])
def test_scan_fails_closed(data):
    with pytest.raises(ValueError):
        check_scan.check(data)


def test_scan_allows_advisory():
    check_scan.check({"Results": [{"Target": "requirements.txt", "Vulnerabilities": [{"Severity": "MEDIUM"}]}]})
