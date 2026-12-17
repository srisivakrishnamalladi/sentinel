from sentinel.integrations.github import GitHubRepositoryClient


def test_public_repository_client_accepts_no_token():
    client = GitHubRepositoryClient("")

    assert client.token == ""
