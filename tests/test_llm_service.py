from app.core.llm_service import classify_job_title, classify_roles_batch, reset_llm_status


def test_classify_job_title_success(mocker):
    reset_llm_status()
    mock_response = mocker.Mock()
    mock_response.read.return_value = b'{"response": "Data Engineer"}'

    mock_urlopen = mocker.patch("urllib.request.urlopen")
    mock_urlopen.return_value.__enter__.return_value = mock_response
    mocker.patch("app.core.llm_service.get_current_model", return_value="llama3.2")

    cat, verified = classify_job_title("spark scala developer", return_verified=True)
    assert cat == "Data Engineer"
    assert verified is True


def test_classify_job_title_rejects_invented_category(mocker):
    reset_llm_status()
    mock_response = mocker.Mock()
    mock_response.read.return_value = b'{"response": "Space Pirate"}'

    mock_urlopen = mocker.patch("urllib.request.urlopen")
    mock_urlopen.return_value.__enter__.return_value = mock_response
    mocker.patch("app.core.llm_service.get_current_model", return_value="llama3.2")

    cat, verified = classify_job_title("frontend wizard", return_verified=True)
    assert cat == "Frontend Wizard"
    assert verified is False


def test_classify_job_title_invalid_json(mocker):
    reset_llm_status()
    mocker.patch("urllib.request.urlopen", side_effect=Exception("Connection refused"))
    mocker.patch("app.core.llm_service.get_current_model", return_value="llama3.2")

    result = classify_job_title("frontend wizard")
    assert result == "Frontend Wizard"


def test_classify_roles_batch_filters_invalid(mocker):
    reset_llm_status()
    mock_response = mocker.Mock()
    mock_response.read.return_value = (
        b'{"response": "{\\"Role A\\": \\"data scientist\\", \\"Role B\\": \\"Hallucinated\\"}"}'
    )
    mock_urlopen = mocker.patch("urllib.request.urlopen")
    mock_urlopen.return_value.__enter__.return_value = mock_response
    mocker.patch("app.core.llm_service.get_current_model", return_value="llama3.2")

    res = classify_roles_batch(["Role A", "Role B"])
    assert res == {"Role A": "Data Scientist"}
