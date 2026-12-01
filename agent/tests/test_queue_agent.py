from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

import agent.__main__ as cli
from agent.queue_agent import MAX_REMINDERS, run_queue
from agent.tests.stubs import FAILS, call, calls, decides, stub


def todos(*items):
    return call(
        "write_todos",
        todos=[{"content": claim_id, "status": status} for claim_id, status in items],
    )


def work(claim_id):
    return call("work_claim", claim_id=claim_id)


def latest_run(client):
    return client.get("/api/runs/latest").json()


def status(client, claim_id):
    return client.get(f"/api/claims/{claim_id}").json()["status"]


def finish(text="Worked the queue."):
    return AIMessage(content=text)


def test_a_run_plans_works_and_ticks_off_its_claims(client):
    queue = stub(
        calls(call("list_waiting_claims")),
        calls(
            todos(("CLM-1001", "in_progress"), ("CLM-1002", "to_do")),
            work("CLM-1001"),
        ),
        calls(
            todos(("CLM-1001", "done"), ("CLM-1002", "in_progress")), work("CLM-1002")
        ),
        calls(todos(("CLM-1001", "done"), ("CLM-1002", "done"))),
        finish("Declined CLM-1001 and referred CLM-1002."),
    )
    claims = stub(*decides("CLM-1001"), *decides("CLM-1002", "refer"))
    lines = []
    summary = run_queue(2, queue, claims, lines.append)
    assert summary == "Declined CLM-1001 and referred CLM-1002."
    assert lines == ["CLM-1001: declined.", "CLM-1002: referred."]
    run = latest_run(client)
    assert run["summary"] == summary
    assert run["finished_at"]
    assert run["todos"] == [
        {"content": "CLM-1001", "status": "done"},
        {"content": "CLM-1002", "status": "done"},
    ]
    queue_list = [m for m in queue.seen[1] if isinstance(m, ToolMessage)]
    assert '"claim_id": "CLM-1025"' in queue_list[0].text
    assert queue.seen[0][-1].text == (
        "Please work the queue. This run can take up to 2 claims."
    )
    waiting = [c for c in client.get("/api/claims").json() if c["status"] == "waiting"]
    assert len(waiting) == 23


def test_each_claim_agent_starts_clean_and_the_queue_sees_one_line(client):
    queue = stub(
        calls(work("CLM-1001")),
        calls(work("CLM-1002")),
        finish(),
    )
    claims = stub(*decides("CLM-1001"), *decides("CLM-1002"))
    run_queue(2, queue, claims)
    second = claims.seen[2]
    assert [m.type for m in second] == ["system", "human"]
    assert second[1].text == "Please decide claim CLM-1002."
    reports = [m.text for m in queue.seen[-1] if isinstance(m, ToolMessage)]
    assert reports == ["CLM-1001: declined.", "CLM-1002: declined."]
    for claim_id in ["CLM-1001", "CLM-1002"]:
        steps = client.get(f"/api/claims/{claim_id}/steps").json()
        assert [s["label"] for s in steps][-1] == "Finishes"
        assert f"claim {claim_id}" not in steps[0]["detail"]


def test_a_run_stops_at_its_cap(client):
    queue = stub(calls(work("CLM-1001")), calls(work("CLM-1002")), finish())
    lines = []
    run_queue(1, queue, stub(*decides("CLM-1001")), lines.append)
    assert lines[1] == (
        "CLM-1002: not started. This run has taken its 1 claim, "
        "so CLM-1002 stays waiting."
    )
    assert status(client, "CLM-1002") == "waiting"
    assert client.get("/api/claims/CLM-1002/steps").json() == []


def test_a_failed_claim_does_not_stop_the_run_and_is_tried_again(client):
    queue = stub(
        calls(work("CLM-1001")),
        calls(work("CLM-1002")),
        calls(work("CLM-1001")),
        finish(),
    )
    claims = stub(*FAILS, *decides("CLM-1002"), *decides("CLM-1001"))
    lines = []
    run_queue(2, queue, claims, lines.append)
    assert lines[0].endswith("back in the queue to try again.")
    assert lines[1:] == ["CLM-1002: declined.", "CLM-1001: declined."]
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["tries"]) == ("decided", 2)


def test_a_claim_that_fails_twice_is_left_for_a_handler(client):
    queue = stub(
        calls(work("CLM-1001")),
        calls(work("CLM-1001")),
        calls(todos(("CLM-1001", "left_for_handler"))),
        finish("CLM-1001 failed twice and is left for a handler."),
    )
    run_queue(1, queue, stub(*FAILS, *FAILS))
    assert status(client, "CLM-1001") == "left_for_handler"
    run = latest_run(client)
    assert run["todos"] == [{"content": "CLM-1001", "status": "left_for_handler"}]
    assert run["summary"] == "CLM-1001 failed twice and is left for a handler."


def test_the_run_checks_for_missed_claims_before_it_finishes(client):
    queue = stub(
        calls(work("CLM-1001")),
        finish("Done."),
        calls(work("CLM-1002")),
        finish("Worked two claims."),
    )
    claims = stub(*decides("CLM-1001"), *decides("CLM-1002"))
    assert run_queue(2, queue, claims) == "Worked two claims."
    reminder = queue.seen[2][-1]
    assert isinstance(reminder, HumanMessage)
    assert reminder.text.startswith(
        "Before you finish: these waiting claims are still within this run's cap: "
        "CLM-1002, CLM-1003,"
    )
    assert status(client, "CLM-1002") == "decided"


def test_a_run_that_keeps_trying_to_finish_is_let_go(client):
    queue = stub(*[finish(f"Done {n}.") for n in range(MAX_REMINDERS + 1)])
    assert run_queue(2, queue, stub()) == f"Done {MAX_REMINDERS}."
    assert len(queue.seen) == MAX_REMINDERS + 1


def test_a_run_without_a_summary_says_so(client):
    queue = stub(calls(work("CLM-1001")), finish(""))
    assert run_queue(1, queue, stub(*decides("CLM-1001"))) == (
        "The run finished without a summary."
    )
    assert latest_run(client)["summary"] == "The run finished without a summary."


def test_command_line(monkeypatch, capsys):
    runs = []

    def fake_run_queue(max_claims, on_line):
        on_line("CLM-1001: declined.")
        runs.append(max_claims)
        return "Worked the queue."

    monkeypatch.setattr(cli, "run_queue", fake_run_queue)
    cli.main(["--max", "5"])
    cli.main([])
    assert runs == [5, 25]
    out = capsys.readouterr().out
    assert out == "CLM-1001: declined.\nWorked the queue.\n" * 2


def test_command_line_with_nothing_waiting(monkeypatch, capsys):
    monkeypatch.setattr(cli.api, "get", lambda path: [])
    cli.main([])
    assert capsys.readouterr().out == "No claims are waiting.\n"
