"""Harmless simulated worker. Never evaluates or executes instruction text."""


def run_once(client, headers: dict[str, str]) -> bool:
    response = client.post("/worker/claim", headers=headers)
    response.raise_for_status()
    job = response.json()
    if job is None:
        return False
    progress = client.post(f"/worker/{job['id']}/heartbeat", headers=headers,
                           json={"claim": job["claim"]})
    progress.raise_for_status()
    cancelled = progress.json()["state"] == "cancel_requested"
    response = client.post(f"/worker/{job['id']}/report", headers=headers, json={
        "claim": job["claim"],
        "outcome": "cancelled" if cancelled else "succeeded",
        "summary": "Simulation cancelled" if cancelled else "Simulation completed",
        "evidence": ["simulated only; no external action"],
        "verification": "not_verified",
    })
    response.raise_for_status()
    return True
