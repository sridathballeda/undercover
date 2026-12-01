def search(client, query):
    return client.get("/api/documents/search", params={"query": query}).json()


def test_list_documents(client):
    wording, manual = client.get("/api/documents").json()
    assert wording["document_id"] == "policy_wording"
    assert wording["title"] == "UnderCover Travel Insurance: Policy Wording"
    assert wording["version"] == "2026.1"
    assert len(wording["sections"]) == 12
    assert wording["sections"][0] == {"number": "1", "title": "Your plan"}
    assert wording["sections"][-1] == {"number": "12", "title": "Definitions"}
    assert manual["document_id"] == "claims_manual"
    assert manual["version"] == "2026.2"
    assert len(manual["sections"]) == 14
    assert manual["sections"][0] == {"number": "1", "title": "Purpose and scope"}
    assert manual["sections"][-1] == {"number": "14", "title": "Records"}


def test_read_section(client):
    section = client.get("/api/documents/claims_manual/sections/9").json()
    assert section["title"] == "Repeat claims"
    assert "third claim within any 12 month period" in section["text"]
    assert "Meals without receipts" not in section["text"]
    assert "Customers stuck at an airport" not in section["text"]
    wording = client.get("/api/documents/policy_wording/sections/3").json()
    assert wording["title"] == "Trip Delay"


def test_unknown_documents_and_sections(client):
    response = client.get("/api/documents/handbook/sections/1")
    assert response.status_code == 404
    assert response.json()["detail"] == "There is no document handbook."
    response = client.get("/api/documents/claims_manual/sections/99")
    assert response.status_code == 404
    assert response.json()["detail"] == "There is no section 99 in the claims manual."
    assert client.get("/api/documents/search", params={"query": ""}).status_code == (
        422
    )


def test_search(client):
    [result] = search(client, "monkey")
    assert (result["document_id"], result["number"]) == ("claims_manual", "7")
    assert result["title"] == "Interpretation notes"
    assert [p[:18] for p in result["paragraphs"]] == ["**Wild animals.** "]
    first = search(client, "meals without receipts")[0]
    assert (first["document_id"], first["number"]) == ("claims_manual", "10")
    first = search(client, "third claim within 12 months")[0]
    assert (first["document_id"], first["number"]) == ("claims_manual", "9")
    assert len(search(client, "third claim within 12 months")) == 3


def test_search_with_no_matches(client):
    assert search(client, "submarine") == []


def test_instructions(client):
    instructions = client.get("/api/instructions").json()
    assert instructions["queue"].startswith("# The UnderCover Agent: running the queue")
    assert instructions["claim"].startswith("# The UnderCover Agent: working a claim")
    assert client.get("/api/policy-wording").status_code == 404
