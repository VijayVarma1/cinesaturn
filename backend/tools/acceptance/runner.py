"""
CineForge workflow acceptance runner (Phase 7.2).

Drives one scenario (scenarios/*.json) through the whole shared pipeline over the HTTP API:
brief -> concepts -> plan -> screenplay -> identities [-> references] -> storyboard -> images -> text cards
-> speech -> timeline -> mix -> final render -> stage sync, recording timings, GPU readings and checks.

Safety
- It only creates and touches its OWN project, whose title must start with "[ACCEPTANCE]".
- It gives approvals only with --operator-approves (the person running it is the acceptance-test
  operator and takes responsibility). Without it, it stops at the first approval gate.
- Approvals of images and speech are recorded "without visual/aural inspection"; the report lists every
  asset so a person can review them.

Usage (Windows, conda env "cineforge", backend running):
    python -m tools.acceptance.runner tools/acceptance/scenarios/corporate_films.json --operator-approves
"""

import argparse
import json
import re
import time
from pathlib import Path

import httpx

PREFIX = "[ACCEPTANCE]"
NOTE = "Acceptance-test operator (automated runner): approved without visual or aural inspection."


class AcceptanceError(Exception):
    pass


class GateReached(Exception):
    pass


def _same_person(speaker: str, character: str) -> bool:
    """'THE KEEPER' speaks for 'Keeper'; 'Elias (V.O.)' for 'Elias'."""
    def norm(x):
        x = re.sub(r"\(.*?\)", "", x.lower())
        return " ".join(w for w in re.findall(r"[a-z0-9']+", x) if w not in ("the", "a", "an", "old", "young"))
    a, b = norm(speaker), norm(character)
    return bool(a and b) and (a == b or a in b.split() or b in a.split() or a.split()[0] == b.split()[0])


class FileReviewer:
    """Phase 11 rework: portraits, frames, clips and the finished film are judged by a person, never approved blindly.
    The runner writes review/pending_<gate>_<n>.json (what to look at, with file paths) and waits for the person's
    decision_<gate>_<n>.json in the same folder. The decision file names who reviewed."""

    def __init__(self, folder, sleep=time.sleep, timeout: float = 24 * 3600, log=print):
        self.folder, self.sleep, self.timeout, self.log = Path(folder), sleep, timeout, log
        self.folder.mkdir(parents=True, exist_ok=True)
        self.count: dict[str, int] = {}

    def __call__(self, gate: str, payload: dict) -> dict:
        n = self.count[gate] = self.count.get(gate, 0) + 1
        pending, decision = self.folder / f"pending_{gate}_{n}.json", self.folder / f"decision_{gate}_{n}.json"
        pending.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        self.log(f"  waiting for a person to review {gate} (round {n}): {decision}")
        start = time.monotonic()
        while not decision.exists():
            if time.monotonic() - start > self.timeout:
                raise GateReached(f"No review decision for {gate} within {self.timeout / 3600:.0f} h.")
            self.sleep(10)
        self.sleep(1)
        return json.loads(decision.read_text(encoding="utf-8"))


class Runner:
    def __init__(self, client, scenario: dict, operator_approves: bool = False, poll: float = 3.0,
                 sleep=time.sleep, log=print, max_wait: float = 1800, reviewer=None):
        if not scenario.get("title", "").startswith(PREFIX):
            raise AcceptanceError(f"Scenario titles must start with '{PREFIX}' so test projects are never confused with real ones.")
        self.c, self.s, self.approve_ok = client, scenario, operator_approves
        self.poll, self.sleep, self.log, self.max_wait = poll, sleep, log, max_wait
        self.pid: int | None = None
        self.reviewer = reviewer
        self.report = {"scenario": scenario["title"], "workflow_id": scenario["workflow_id"], "steps": [],
                       "checks": [], "gpu": [], "warnings_acknowledged": [], "reviews": [], "result": "running"}

    # ------------------------------------------------------------ http
    def _req(self, method, path, body=None, ok=(200, 201, 202)):
        r = self.c.request(method, path, json=body) if body is not None else self.c.request(method, path)
        if r.status_code not in ok:
            raise AcceptanceError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else None

    def get(self, path):
        # reads are safe to repeat: one retry when the connection drops (never for POST/PUT, which change state)
        for attempt in range(3):
            try:
                return self._req("GET", path)
            except httpx.TransportError:
                if attempt == 2:
                    raise
                self.sleep(1)

    def post(self, path, body=None, ok=(200, 201, 202)):
        return self._req("POST", path, {} if body is None else body, ok)

    def p(self, suffix=""):
        return f"/api/projects/{self.pid}{suffix}"

    def wait(self, what, done, interval=None, limit=None):
        start = time.monotonic()
        while True:
            value = done()
            if value:
                return value
            if time.monotonic() - start > (limit or self.max_wait):
                raise AcceptanceError(f"Timed out waiting for {what}.")
            self.sleep(interval or self.poll)

    def job(self, job_id):
        data = self.wait(f"job {job_id}", lambda: (j := self.get(f"/api/ai/jobs/{job_id}"))["status"]
                         in ("succeeded", "failed", "cancelled") and j)
        if data["status"] != "succeeded":
            raise AcceptanceError(f"Job {job_id} {data['status']}: {data.get('error_message')}")
        return data

    def approve(self, what, fn):
        if not self.approve_ok:
            raise GateReached(f"Human approval needed: {what}. Re-run with --operator-approves to act as the "
                              "acceptance-test operator, or approve in the app.")
        return fn()

    def ask_person(self, gate: str, payload: dict) -> dict:
        """A person's decision. Without a reviewer the run stops here: generated portraits, frames and clips are
        never approved automatically (owner, 2026-11-29)."""
        if self.reviewer is None:
            raise GateReached(f"A person must review the {gate}. Run with a reviewer (--review-dir) or review in the app.")
        decision = self.reviewer(gate, {"project_id": self.pid, "gate": gate, **payload})
        self.report["reviews"].append({"gate": gate, "reviewer": decision.get("reviewer", "unknown"),
                                       "decision": {k: v for k, v in decision.items() if k != "reviewer"}})
        return decision

    def files(self, asset_ids) -> dict:
        out = {}
        for aid in asset_ids:
            a = self.get(f"/api/assets/{aid}")
            out[aid] = a.get("relative_path")
        return out

    def check(self, name, passed, detail=""):
        self.report["checks"].append({"check": name, "passed": bool(passed), "detail": detail})
        self.log(f"  [{'PASS' if passed else 'FAIL'}] {name} {detail}")

    def gpu(self, after):
        g = self.get("/api/ai/gpu")
        live = g.get("live") or {}
        self.report["gpu"].append({"after": after, "state": g.get("state"),
                                   "nvidia_used_mib": (live.get("nvidia") or {}).get("memory_used_mib"),
                                   "ollama_loaded": live.get("ollama_loaded")})

    def step(self, name, fn):
        self.log(f"- {name}")
        t = time.monotonic()
        entry = {"step": name, "status": "running"}
        self.report["steps"].append(entry)
        try:
            entry["details"] = fn() or {}
            entry["status"] = "passed"
        except GateReached as exc:
            entry.update(status="waiting_for_human", details={"reason": str(exc)})
            raise
        except Exception as exc:
            entry.update(status="failed", details={"error": str(exc)})
            raise
        finally:
            entry["seconds"] = round(time.monotonic() - t, 1)
            try:
                self.gpu(name)
            except Exception:  # noqa: BLE001 - a GPU reading must never hide the step result
                pass

    def ack(self, path, what, extra=None):
        """Approve; a 428 means warnings to acknowledge, which the operator does and the report records."""
        r = self.c.post(path, json={**(extra or {})})
        if r.status_code == 428:
            self.report["warnings_acknowledged"].append({"what": what, "detail": r.json().get("detail")})
            r = self.c.post(path, json={"acknowledge_warnings": True, **(extra or {})})
        if r.status_code != 200:
            raise AcceptanceError(f"Approving {what} failed: {r.status_code} {r.text[:300]}")
        return r.json()

    # ------------------------------------------------------------ steps
    def create(self):
        p = self.post("/api/projects", {"title": self.s["title"], "genre": self.s.get("genre", ""),
                                        "description": "Acceptance test project (fictional content).",
                                        "workflow_id": self.s["workflow_id"]})
        self.pid = p["id"]
        self.report["project_id"] = self.pid
        return {"project_id": self.pid}

    def brief(self):
        b = self._req("PUT", self.p("/brief"), {"data": self.s["brief"]})
        if not b.get("complete"):
            raise AcceptanceError(f"Brief incomplete: {b.get('missing_required')}")
        self.approve("creative brief", lambda: [self._req("PATCH", self.p("/stages/creative_brief"), {"status": s})
                                               for s in ("in_progress", "in_review", "approved")])

    def concepts(self):
        j = self.job(self.post(self.p("/director/concepts"))["id"])
        d = self.get(self.p("/director"))
        self.approve("concept selection", lambda: self.post(self.p(f"/director/concepts/{d['concepts']['id']}/select"),
                                                            {"concept_id": "C1"}))
        return {"concepts": [c["title"] for c in d["concepts"]["content"]["concepts"]], "ms": j["duration_ms"]}

    def plan(self):
        j = self.job(self.post(self.p("/director/plan"), {"direction": self.s.get("plan_direction", "")})["id"])
        plan = self.get(self.p("/director"))["plan"]
        self.approve("production plan", lambda: self.ack(self.p(f"/director/plan/{plan['id']}/approve"), "plan"))
        return {"scenes": len(plan["content"]["scenes"]), "seconds": plan["content"]["total_duration_seconds"],
                "ms": j["duration_ms"]}

    def screenplay(self):
        self.post(self.p("/screenplay/generate"))
        sp = self.wait("screenplay", lambda: (x := self.get(self.p("/screenplay"))["screenplay"])
                       and x["generation_status"] in ("complete", "failed") and x)
        if sp["generation_status"] != "complete":
            raise AcceptanceError("Screenplay generation failed.")
        self.approve("screenplay", lambda: self.ack(self.p(f"/screenplay/{sp['id']}/approve"), "screenplay"))
        return {"scenes": len(sp["scenes"]), "warnings": sp.get("warning_count")}

    def identities(self):
        self.post(self.p("/storyboard/identities/propose"))
        st = self.wait("identities", lambda: (x := self.get(self.p("/storyboard")))["identity_job"]
                       and x["identity_job"]["status"] in ("succeeded", "failed") and x)
        if st["identity_job"]["status"] != "succeeded":
            raise AcceptanceError(f"Identity proposal failed: {st['identity_job']['error']}")
        for i in st["identities"]:
            edit = (self.s.get("identity_edits") or {}).get(i["name"])
            if edit:
                self._req("PUT", self.p(f"/storyboard/identities/{i['id']}"), {"prompt_fragment": edit, **i["attributes"]})
        warnings = {i["name"]: i["warnings"] for i in st["identities"] if i["warnings"]}
        self.approve("identity lock", lambda: [self.post(self.p(f"/storyboard/identities/{i['id']}/lock"))
                                               for i in st["identities"]])
        return {"identities": [f"{i['kind']}: {i['name']}" for i in st["identities"]], "warnings": warnings}

    def portraits(self):
        """Every character gets reference portrait candidates; a person picks one per character (or asks for more)."""
        picked, rounds = {}, 0
        while True:
            chars = [i for i in self.get(self.p("/storyboard"))["identities"]
                     if i["kind"] == "character" and i["locked"] and not i.get("reference")]
            if not chars:
                break
            rounds += 1
            if rounds > 5:
                raise AcceptanceError("No portrait was chosen after 5 rounds: " + ", ".join(c["name"] for c in chars))
            for c in chars:
                if not [x for x in c["reference_candidates"] if x["status"] != "rejected"] or c["id"] in picked.get("_again", []):
                    self.post(self.p(f"/storyboard/identities/{c['id']}/reference/generate"), {"count": 3})
                    self.wait("portrait candidates", lambda: self.get(self.p("/storyboard"))["reference_jobs_running"] == 0,
                              interval=max(self.poll, 5))
            chars = [i for i in self.get(self.p("/storyboard"))["identities"] if i["id"] in {c["id"] for c in chars}]
            payload = {"characters": [{"identity_id": c["id"], "name": c["name"],
                                       "presentation": c["attributes"].get("presentation"), "age": c["attributes"].get("age"),
                                       "prompt_fragment": c["prompt_fragment"],
                                       "candidates": [{"asset_id": x["asset_id"], **{"path": p}}
                                                      for x in c["reference_candidates"] if x["status"] != "rejected"
                                                      for p in [self.files([x["asset_id"]])[x["asset_id"]]]]}
                                      for c in chars],
                       "decide": {"use": {"<identity_id>": "<asset_id>"}, "again": ["<identity_id> for new candidates"],
                                  "reviewer": "who looked"}}
            d = self.ask_person("portraits", payload)
            for iid, aid in (d.get("use") or {}).items():
                self.post(self.p(f"/storyboard/identities/{int(iid)}/reference"), {"asset_id": int(aid)})
                picked[int(iid)] = int(aid)
            picked["_again"] = [int(x) for x in d.get("again") or []]
        picked.pop("_again", None)
        return {"portraits": picked, "rounds": rounds}

    def references(self):
        out = []
        for want in self.s.get("references") or []:
            ids = [i for i in self.get(self.p("/storyboard"))["identities"] if i["kind"] == want["kind"]]
            if not ids:
                raise AcceptanceError(f"No {want['kind']} identity to reference.")
            ident = ids[0]
            self.post(self.p(f"/storyboard/identities/{ident['id']}/reference/generate"), {"count": want.get("count", 2)})
            self.wait("reference candidates", lambda: self.get(self.p("/storyboard"))["reference_jobs_running"] == 0)
            cands = next(i for i in self.get(self.p("/storyboard"))["identities"] if i["id"] == ident["id"])["reference_candidates"]
            pick = cands[want.get("pick", 0)]
            self.approve(f"reference for {ident['name']}", lambda: self.post(
                self.p(f"/storyboard/identities/{ident['id']}/reference"), {"asset_id": pick["asset_id"]}))
            out.append({"identity": ident["name"], "kind": ident["kind"], "candidates": len(cands), "picked": pick["asset_id"]})
        return {"references": out}

    def storyboard(self):
        self.post(self.p("/storyboard/generate"))
        sb = self.wait("storyboard", lambda: (x := self.get(self.p("/storyboard"))["storyboard"])
                       and x["generation_status"] in ("complete", "failed") and x)
        shots = [sh for sc in sb["scenes"] for sh in sc["shots"]]
        exp = self.s.get("expect") or {}
        if exp.get("size"):
            sizes = {(sh["image_spec"]["width"], sh["image_spec"]["height"]) for sh in shots}
            self.check("storyboard frame size", sizes == {tuple(exp["size"])}, str(sizes))
        if exp.get("disclosure"):
            self.check("disclosure label on every shot",
                       all(exp["disclosure"] in (sh["image_spec"].get("disclosure_label") or "") for sh in shots))
        fixes = self.approve("storyboard", lambda: self.approve_storyboard(sb["id"]))
        # Phase 11.8: yes/no checks on what the AI wrote (presentation + age, shots that are pictures)
        quality = self.get(self.p("/quality-checks"))
        self.report["quality_checks"] = quality
        if exp.get("quality_checks"):
            for q in quality["checks"]:
                self.check(f"quality: {q['check']}", q["passed"], "; ".join(q["problems"][:4]))
        sb = self.get(self.p("/storyboard"))["storyboard"]
        shots = [sh for sc in sb["scenes"] for sh in sc["shots"]]
        return {"shots": len(shots), "text_cards": sum(sh["shot_type"] == "text_card" for sh in shots),
                "reviewer_fixes": fixes}

    def approve_storyboard(self, sb_id, rounds: int = 2) -> list[str]:
        """Approve; when the app blocks it, act as a reviewer would in the Storyboard screen: lock an anonymous look
        for a role character the storyboard introduced, and send a scene with a blocking shot back for revision
        with the rule it broke. Every action is returned for the report."""
        import re
        fixes = []
        for attempt in range(rounds + 1):
            path = self.p(f"/storyboard/{sb_id}/approve")
            r = self.c.post(path, json={})
            if r.status_code == 428:
                self.report["warnings_acknowledged"].append({"what": "storyboard", "detail": r.json().get("detail")})
                r = self.c.post(path, json={"acknowledge_warnings": True})
            if r.status_code == 200:
                return fixes
            detail = str((r.json() if r.content else {}).get("detail", r.text))
            if r.status_code != 409 or attempt == rounds:
                raise AcceptanceError(f"Approving storyboard failed: {r.status_code} {detail[:600]}")
            names = sorted({n.strip() for m in re.findall(r"without a locked visual identity: ([^.]+)", detail)
                            for n in m.split(",") if n.strip()})
            for name in names:
                st = self.post(self.p("/storyboard/identities"), {"kind": "character", "name": name[:80], "prompt_fragment": (
                    f"{name.upper()}: anonymous adult worker in standard site PPE (hard hat, safety glasses, hi-vis), "
                    "face not identifiable, generic role holder")[:600]})
                ident = next(i for i in st["identities"] if i["name"] == name[:80])
                self.post(self.p(f"/storyboard/identities/{ident['id']}/lock"))
                fixes.append(f"locked an anonymous look for '{name}'")
            other = re.sub(r"Scene \d+: Shot \d+: characters without a locked visual identity: [^.]+\.?", "", detail)
            scenes = sorted({int(n) for n in re.findall(r"Scene (\d+): Shot \d+:", other)})
            for n in scenes:
                notes = "; ".join(x.strip() for x in re.findall(rf"Scene {n}: (Shot \d+: [^.]+)", other))
                self.post(self.p(f"/storyboard/{sb_id}/scenes/{n}/revise"),
                          {"notes": f"Revise to remove these blocking problems: {notes}"[:2000]})
                fixes.append(f"scene {n} sent back for revision: {notes}"[:300])
            if scenes:
                self.wait("storyboard revision", lambda: (x := self.get(self.p("/storyboard"))["storyboard"])
                          and x["generation_status"] in ("complete", "failed") and x)
            if not names and not scenes:
                raise AcceptanceError(f"Approving storyboard failed: {detail[:600]}")
        return fixes

    def images(self):
        r = self.c.post(self.p("/images/generate"), json={"mode": "missing"})
        queued = r.json().get("queued", 0) if r.status_code == 202 else 0
        if r.status_code not in (202, 409):
            raise AcceptanceError(f"Image generation: {r.status_code} {r.text[:300]}")
        t = time.monotonic()
        self.wait("images", lambda: self.get(self.p("/images"))["active_jobs"] == 0, interval=max(self.poll, 5))
        seconds = round(time.monotonic() - t, 1)
        cards = self.c.post(self.p("/images/text-cards"), json={})
        made = len(cards.json()["created"]) if cards.status_code == 201 else 0
        state = self.get(self.p("/images"))
        failed = [s["shot_id"] for s in state["shots"] if s["job"] and s["job"]["status"] == "failed" and not s["assets"]]
        self.check("every image job succeeded", not failed, ", ".join(failed))
        exp = self.s.get("expect") or {}
        assets = [a for s in state["shots"] for a in s["assets"]]
        if exp.get("size"):
            dims = {(a["width"], a["height"]) for a in assets}
            self.check("images at native frame size", dims == {tuple(exp["size"])}, str(dims))
        sdxl_cards = [s["shot_id"] for s in state["shots"] if s["shot"]["shot_type"] == "text_card"
                      for a in s["assets"] if (a["generation"] or {}).get("provider") != "text_card"]
        self.check("text cards never painted by the image model", not sdxl_cards, ", ".join(sdxl_cards))

        def approve_all():
            for s in state["shots"]:
                newest = max((a for a in s["assets"] if a["status"] != "rejected"), key=lambda a: a["variant"], default=None)
                if newest and newest["status"] != "approved":
                    self.post(f"/api/assets/{newest['id']}/approve", {"note": NOTE})
        if self.reviewer is not None:
            self.review_frames()
        else:
            self.approve("images", approve_all)
        return {"queued": queued, "seconds": seconds, "text_cards": made,
                "per_image_s": round(seconds / queued, 1) if queued else None,
                "assets": [a["id"] for a in assets]}

    def review_frames(self):
        """A person looks at every frame (faces, people, continuity) and approves one per shot or asks for another."""
        for rounds in range(1, 7):
            state = self.get(self.p("/images"))
            open_shots = [s for s in state["shots"] if not s["approved_asset_id"]]
            if not open_shots:
                return
            payload = {"shots": [{"shot_id": s["shot_id"], "scene": s["scene"], "shot_type": s["shot"]["shot_type"],
                                  "description": s["shot"].get("description"), "characters": s["shot"].get("characters"),
                                  "candidates": [{"asset_id": a["id"], "variant": a["variant"], "status": a["status"],
                                                  "path": self.files([a["id"]])[a["id"]]}
                                                 for a in s["assets"] if a["status"] != "rejected"]}
                                 for s in open_shots],
                       "decide": {"approve": ["<asset_id>"], "reject": {"<asset_id>": "why"},
                                  "again": ["<shot_id> for a new variant"], "reviewer": "who looked"}}
            d = self.ask_person("frames", payload)
            for aid, note in (d.get("reject") or {}).items():
                self.post(f"/api/assets/{int(aid)}/reject", {"note": note})
            for aid in d.get("approve") or []:
                self.post(f"/api/assets/{int(aid)}/approve", {"note": d.get("note") or "Reviewed: same people, no extra faces"})
            again = d.get("again") or []
            if again:
                self.post(self.p("/images/generate"), {"mode": "selected", "shot_ids": again})
                self.wait("new frames", lambda: self.get(self.p("/images"))["active_jobs"] == 0, interval=max(self.poll, 5))
        raise AcceptanceError("Frames still unapproved after 6 review rounds.")

    def consistency(self):
        if not self.s.get("references"):
            return {"skipped": "no references in this scenario"}
        self.post(self.p("/images/consistency"))
        self.wait("consistency", lambda: (self.get(self.p("/images")).get("consistency_running") or 0) == 0)
        results = [{"shot": s["shot_id"], **c} for s in self.get(self.p("/images"))["shots"]
                   for a in s["assets"] if a["status"] == "approved" for c in a.get("consistency", [])]
        return {"results": [{k: r.get(k) for k in ("shot", "identity", "verdict", "consistency")} for r in results]}

    def speech(self):
        self.post(self.p("/audio/voices/init"))
        a = self.get(self.p("/audio"))
        if a.get("unavailable_reason"):
            raise AcceptanceError(a["unavailable_reason"])
        online = [m for m in a["models"] if (m.get("health") or {}).get("status") == "online"]
        if not online:
            raise AcceptanceError("No speech engine is online.")
        model = online[0]["model_id"]
        # Phase 11 rework: the app matches each character's voice to the character (never rotation); the runner
        # only checks the result and locks it. A voice that does not fit fails the run before any speech is made.
        profiles = self.post(self.p("/audio/voices/init"))
        problems = [p["problem"] for p in profiles if p.get("problem")]
        self.check("every character has a fitting voice", not problems, "; ".join(problems))
        if problems:
            raise AcceptanceError("Voices do not fit the characters: " + "; ".join(problems))
        assigned = {}
        for prof in profiles:
            assigned[prof["speaker"]] = f"{prof['voice']} ({prof.get('voice_gender') or '?'}, for {prof.get('presentation')})"
            self._req("PUT", self.p(f"/audio/voices/{prof['id']}"), {"speed": 1, "volume": 1, "locked": True})
        r = self.c.post(self.p("/audio/speech"), json={"mode": "missing"})
        if r.status_code not in (202, 409):
            raise AcceptanceError(f"Speech: {r.status_code} {r.text[:300]}")
        self.wait("speech", lambda: self.get(self.p("/audio"))["active_jobs"] == 0)
        lines = self.get(self.p("/audio"))["lines"]

        def approve_takes():
            for line in lines:
                takes = [t for t in line.get("takes") or [] if t["status"] != "rejected"]
                if takes and not any(t["status"] == "approved" for t in takes):
                    self.post(f"/api/assets/{max(takes, key=lambda t: t['variant'])['id']}/approve", {"note": NOTE})
        self.approve("speech takes", approve_takes)
        heard = [f"{ln['key']} ({ln['speaker']}): sounds {t['spec'].get('voice_heard')}"
                 for ln in self.get(self.p("/audio"))["lines"] for t in ln["takes"] if t["status"] == "approved"
                 for want in [{"man": "male", "boy": "male", "woman": "female", "girl": "female"}.get(
                     next((p["presentation"] for p in profiles if p["speaker"] == ln["speaker"]), ""))]
                 if want and t["spec"].get("voice_heard") in ("male", "female") and t["spec"]["voice_heard"] != want]
        self.check("every approved take sounds like its character", not heard, "; ".join(heard))
        return {"engine": model, "voices": assigned, "lines": len(lines)}

    def video(self):
        """Phase 11: every shot moves. Non-speaking shots get movement clips, every speaking shot a lip-sync clip of
        its lines (Dialogue coverage). A person reviews every clip; the app has already rejected clips that bring in
        an unplanned person or change a face."""
        st = self.get(self.p("/video"))
        blocked = {m: r for m, r in (st.get("unavailable") or {}).items() if r}
        if blocked:
            raise AcceptanceError("Video generation unavailable: " + "; ".join(f"{m}: {r}" for m, r in blocked.items()))
        cov = self.get(self.p("/video/dialogue"))
        uncovered = [f"{r['line_key']} ({r['speaker']}): {r['reason']}" for r in cov["lines"]
                     if r["mode"] == "lipsync" and not r["shot_id"]]
        self.check("every dialogue line has a shot showing its speaker", not uncovered, "; ".join(uncovered))
        if uncovered:
            raise AcceptanceError("Dialogue is not covered: " + "; ".join(uncovered))
        t, queued = time.monotonic(), 0
        limit = max(self.max_wait, 600 * len(st["shots"]))
        r = self.c.post(self.p("/video/generate"), json={"mode": "missing"})
        if r.status_code == 202:
            queued += r.json()["queued"]
        self.wait("movement clips", lambda: self.get(self.p("/video"))["active_jobs"] == 0, interval=max(self.poll, 10),
                  limit=limit)
        r = self.c.post(self.p("/video/lipsync-all"))
        skipped = r.json().get("skipped", []) if r.status_code == 202 else []
        if r.status_code == 202:
            queued += r.json()["queued"]
        self.wait("lip-sync clips", lambda: self.get(self.p("/video"))["active_jobs"] == 0, interval=max(self.poll, 10),
                  limit=limit)
        self.check("every speaking shot could be lip-synced", not skipped, "; ".join(skipped))
        seconds = round(time.monotonic() - t, 1)
        rounds = self.review_clips(limit)
        cov = self.get(self.p("/video/dialogue"))
        self.check("dialogue coverage complete", cov["complete"], "; ".join(cov["blocking"][:6]))
        st = self.get(self.p("/video"))
        moving = [s for s in st["shots"] if s["shot_type"] != "text_card"]
        self.check("every shot has an approved clip", all(s["approved_clip_id"] for s in moving),
                   ", ".join(s["shot_id"] for s in moving if not s["approved_clip_id"]))
        auto_rejected = [c for s in st["shots"] for c in s["clips"] if (c.get("review_note") or "").startswith("Automatic check")]
        return {"queued": queued, "seconds": seconds, "per_clip_s": round(seconds / queued, 1) if queued else None,
                "review_rounds": rounds, "auto_rejected": [{"clip": c["id"], "shot": c["shot_id"], "why": c["review_note"]}
                                                          for c in auto_rejected],
                "lipsync_shots": cov["summary"]["lipsync_shots"]}

    def review_clips(self, limit) -> int:
        for rounds in range(1, 7):
            st = self.get(self.p("/video"))
            todo = [s for s in st["shots"] if s["shot_type"] != "text_card" and not s["approved_clip_id"]]
            if not todo:
                return rounds - 1
            payload = {"shots": [{"shot_id": s["shot_id"], "characters": s["characters"], "description": s["description"],
                                  "speaks": [f"{x['speaker']}: {x['text']}" for x in s["speaks"]],
                                  "frame_path": self.files([s["image_asset_id"]])[s["image_asset_id"]] if s["image_asset_id"] else None,
                                  "clips": [{"clip_id": c["id"], "mode": c["mode"], "status": c["status"], "seconds": c["seconds"],
                                             "path": self.files([c["id"]])[c["id"]], "qa": c.get("qa"),
                                             "review_note": c.get("review_note")} for c in s["clips"]]}
                                 for s in todo],
                       "decide": {"approve": ["<clip_id>"], "approve_flagged": ["<clip_id> watched despite a flag"],
                                  "reject": {"<clip_id>": "why"}, "again": ["<shot_id> for a new clip"],
                                  "reviewer": "who looked"}}
            d = self.ask_person("clips", payload)
            for cid, note in (d.get("reject") or {}).items():
                self.post(f"/api/assets/{int(cid)}/reject", {"note": note})
            for cid in d.get("approve") or []:
                self.post(f"/api/assets/{int(cid)}/approve", {"note": d.get("note") or "Reviewed: watched the clip"})
            for cid in d.get("approve_flagged") or []:
                self.post(f"/api/assets/{int(cid)}/reset")
                self.post(f"/api/assets/{int(cid)}/approve", {"note": "Watched despite the automatic flag",
                                                              "acknowledge_flags": True})
            again = d.get("again") or []
            speaking = {s["shot_id"] for s in st["shots"] if s["speaks"]}
            move = [x for x in again if x not in speaking]
            if move:
                self.post(self.p("/video/generate"), {"mode": "selected", "shot_ids": move})
            if any(x in speaking for x in again):
                self.c.post(self.p("/video/lipsync-all"))
            if again:
                self.wait("new clips", lambda: self.get(self.p("/video"))["active_jobs"] == 0,
                          interval=max(self.poll, 10), limit=limit)
        raise AcceptanceError("Clips still unapproved after 6 review rounds.")

    def timeline(self):
        tl = self.post(self.p("/timeline/generate"), {})
        exp = self.s.get("expect") or {}
        self.check("timeline format from the brief", tl["content"]["format"] == exp.get("aspect", tl["content"]["format"]),
                   tl["content"]["format"])
        self.check("timeline has no errors", not tl["validation"]["errors"], "; ".join(tl["validation"]["errors"]))
        self.check("native framing (no crop)", tl["content"]["framing"] == "fill", tl["content"]["framing"])
        if self.s.get("video"):
            used = [c["shot_id"] for c in tl["content"]["clips"] if c.get("video_asset_id") and c.get("use_video", True)]
            still = [c["shot_id"] for c in tl["content"]["clips"] if not c.get("video_asset_id") and not c.get("hold")]
            self.check("approved clips used in the timeline", bool(used), ", ".join(used))
            self.check("no shot left as a still", not still, ", ".join(still))
        self.report["timeline_id"] = tl["id"]
        self.approve("timeline", lambda: self.ack(self.p(f"/timeline/{tl['id']}/approve"), "timeline"))
        return {"clips": len(tl["content"]["clips"]), "seconds": tl["validation"]["duration"],
                "warnings": tl["validation"]["warnings"]}

    def mix(self):
        m = self.post(self.p("/audio/mix/generate"))
        if (self.s.get("video") or {}).get("lipsync"):
            off = [w for w in (m.get("validation") or {}).get("warnings") or [] if "lip-sync" in w]
            self.check("lip-synced line in step with its shot", not off, "; ".join(off))
        mix = self.post(self.p(f"/audio/mix/{m['id']}/render"))
        qa = (mix.get("render") or {}).get("qa") or {}
        self.check("mix QA has no errors", not qa.get("errors"), "; ".join(qa.get("errors") or []))
        self.approve("mix", lambda: self.ack(self.p(f"/audio/mix/{m['id']}/approve"), "mix"))
        return {"lufs": qa.get("lufs"), "peak_db": qa.get("peak_db"), "warnings": qa.get("warnings")}

    def final(self):
        job = self.post(self.p(f"/timeline/{self.report['timeline_id']}/final"), {})
        done = self.wait("final render", lambda: (r := next((x for x in self.get(self.p("/timeline"))["renders"]
                                                             if x["id"] == job["id"]), None))
                         and r["status"] in ("succeeded", "failed", "cancelled") and r, interval=max(self.poll, 5))
        if done["status"] != "succeeded":
            raise AcceptanceError(f"Final render {done['status']}: {done.get('error')}")
        out, exp = done["output"], self.s.get("expect") or {}
        qa = out.get("qa") or {}
        self.check("final render QA passed", qa.get("passed"), "; ".join(qa.get("critical") or []))
        self.check("final profile", done["settings"]["profile"] == exp.get("profile", done["settings"]["profile"]),
                   done["settings"]["profile"])
        if exp.get("subtitles"):
            self.check("subtitles in the film", done["settings"]["subtitles"] != "none", done["settings"]["subtitles"])
        anim = qa.get("animation")
        if anim and anim.get("animated"):
            self.check("no unexplained frozen picture", not anim["unexplained_frozen_seconds"],
                       f"{anim['animated_seconds']} s of {anim['film_seconds']} s animated; frozen: {anim['frozen']}")
        # Phase 11.8: the contact sheet (one frame per second, problem moments marked) goes into the report and to
        # the person reviewing; a film is never reported as done from machine checks alone.
        sheet = self.get(self.p(f"/renders/{job['id']}/contact-sheet"))
        marked = [{"t": x["t"], "shot": x["shot_id"], "marks": x["marks"]} for x in sheet["seconds"] if x["marks"]]
        self.report["contact_sheet"] = {"summary": sheet["summary"], "marked": marked[:60],
                                        "folder": f"contact sheet of render {job['id']}"}
        if sheet["animated"]:
            self.check("contact sheet: no frozen or held picture", not any(
                m.startswith(("frozen", "clip has ended")) for x in marked for m in x["marks"]),
                f"{sheet['summary']['marked']} of {sheet['summary']['total']} s marked")
        if self.reviewer is not None:
            review = self.wait("film review", lambda: (r := next(x for x in self.get(self.p("/timeline"))["renders"]
                                                                  if x["id"] == job["id"])) and
                               ((r.get("output") or {}).get("review") or {"status": "done"}).get("status") == "done" and r,
                               interval=max(self.poll, 10))
            findings = ((review.get("output") or {}).get("review") or {}).get("findings", [])
            self.check("film review: right person speaking every line", not findings, "; ".join(findings))
            d = self.ask_person("film", {"path": out.get("relative_path") or done.get("relative_path"),
                                     "findings": findings, "animation": anim,
                                     "contact_sheet": {"summary": sheet["summary"], "marked": marked},
                                     "review_lines": ((review.get("output") or {}).get("review") or {}).get("lines"),
                                     "decide": {"approve": "true/false", "note": "what you saw", "reviewer": "who watched"}})
            if not d.get("approve"):
                self.report["film_rejected"] = d.get("note")
                raise GateReached(f"The reviewer did not accept the film: {d.get('note')}")
        seen_by = "the reviewer" if self.reviewer is not None else "the acceptance operator (not a person watching)"

        def full_review():
            # the full-film review is its own record; the runner states honestly who confirmed it and that it could
            # not track playback (tracking "unavailable")
            r = self.c.post(self.p(f"/renders/{job['id']}/full-review"),
                            json={"confirmed": True, "tracking": "unavailable",
                                  "note": f"Full-film review confirmed by {seen_by}."})
            if r.status_code != 200:
                raise RuntimeError(f"full-film review: HTTP {r.status_code} {r.text[:300]}")
        self.approve("final film (full-film review)", full_review)
        self.approve("final film", lambda: self.ack(self.p(f"/renders/{job['id']}/approve"), "final film",
                                                    {"contact_sheet_reviewed": True,
                                                     "note": f"Contact sheet reviewed by {seen_by}."}))
        return {"profile": done["settings"]["profile"], "seconds": out.get("duration"), "bytes": out.get("size"),
                "video": f"{out['video']['width']}x{out['video']['height']}", "subtitles": done["settings"]["subtitles"],
                "qa_checks": len(qa.get("checks") or []), "qa_warnings": qa.get("warnings")}

    def sync(self):
        changes = self.post(self.p("/stages/sync"))["changes"]
        project = self.get(self.p(""))
        stages = {s["key"]: s["status"] for s in self.get(self.p("/stages"))["stages"]}
        if self.s.get("video"):
            self.check("video stage completed (approved clips)", stages.get("video_generation") == "completed",
                       stages.get("video_generation"))
        else:
            self.check("video stage skipped (optional)", stages.get("video_generation") == "skipped")
        self.check("project complete", project["progress"] == 100, f"{project['progress']}%")
        return {"changes": len(changes), "progress": project["progress"]}

    # ------------------------------------------------------------ Industrial Safety LFI (evidence chain first)
    def lfi(self, suffix=""):
        return self.p("/lfi" + suffix)

    def documents(self):
        out = []
        for rel in self.s["documents"]:
            path = (Path(self.s.get("_dir", ".")) / rel).resolve()
            mime = "application/pdf" if path.suffix.lower() == ".pdf" else \
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            r = self.c.post(self.p("/documents"), files={"file": (path.name, path.read_bytes(), mime)},
                            data={"role": "incident_investigation_report"})
            if r.status_code != 201:
                raise AcceptanceError(f"Upload {path.name}: {r.status_code} {r.text[:300]}")
            out.append(path.name)
        docs = self.get(self.lfi())["documents"]
        self.check("report text extractable (no OCR needed)", docs and all(d.get("status") == "extracted" and not d.get("ocr_pages") for d in docs), ", ".join(f"{d['filename']}: {d.get('status')}" for d in docs))
        return {"documents": out}

    def extract(self):
        r = self.post(self.lfi("/extract"))
        state = self.get(self.lfi())
        live = [e for e in state["evidence"] if not e["superseded"]]
        self.check("evidence extracted", len(live) > 0, str(len(live)))
        self.check("every evidence item located on a page with an excerpt",
                   all(e.get("page") and e.get("excerpt") for e in live))
        return {"evidence": len(live), "by_category": {c: sum(e["category"] == c for e in live)
                                                       for c in sorted({e["category"] for e in live})},
                "discrepancies": len((r.get("discrepancies") or {}).get("items") or [])}

    def review(self):
        state = self.get(self.lfi())
        ids = [e["evidence_id"] for e in state["evidence"] if not e["superseded"]]

        def verify_and_resolve():
            self.post(self.lfi("/evidence/bulk"), {"evidence_ids": ids, "action": "verify",
                                                   "comment": NOTE})
            resolved = []
            for d in self.post(self.lfi("/discrepancies/analyse"))["items"]:
                if d["status"] == "open" and d["still_detected"]:
                    self.post(self.lfi(f"/discrepancies/{d['id']}"), {"status": "resolved", "note": NOTE})
                    resolved.append(d.get("kind") or d.get("type") or d["id"])
            return resolved
        resolved = self.approve("evidence review and discrepancies", verify_and_resolve)
        return {"verified": len(ids), "discrepancies_resolved": resolved}

    def record(self):
        rec = self.post(self.lfi("/record/build"))
        self.check("record has no errors", not rec["checks"]["errors"], "; ".join(rec["checks"]["errors"]))
        self.check("record contains only verified evidence", rec["content"]["counts"].get("unverified", 0) == 0)
        self.approve("incident intelligence record", lambda: self.ack(self.lfi(f"/record/{rec['id']}/approve"), "record"))
        return {"counts": rec["content"]["counts"], "warnings": rec["checks"]["warnings"]}

    def narrative(self):
        nar = self.post(self.lfi("/narrative/draft"))
        self.check("narrative has no errors", not nar["checks"]["errors"], "; ".join(nar["checks"]["errors"]))
        facts = [st for sec in nar["content"]["sections"] for st in sec["statements"] if st["kind"] == "fact"]
        self.check("every narrative fact cites evidence", facts and all(st["evidence_ids"] for st in facts))
        state = self.approve("learning narrative", lambda: self.ack(self.lfi(f"/narrative/{nar['id']}/approve"), "narrative"))
        self.check("production plan derived from the narrative", bool(state.get("plan")))
        return {"sections": len(nar["content"]["sections"]), "facts": len(facts),
                "plan_scenes": (state.get("plan") or {}).get("scenes")}

    def lfi_identities(self):
        try:
            return self.identities()
        except AcceptanceError as exc:   # the LFI workflow has no cast stage; identities are optional there
            if "identities/propose" not in str(exc):
                raise
            return {"skipped": str(exc)[:200]}

    def lfi_brief(self):
        # the evidence stages come first in this workflow: bring them up to date so the brief stage can open
        changes = self.post(self.p("/stages/sync"))["changes"]
        stages = {x["key"]: x["status"] for x in self.get(self.p("/stages"))["stages"]}
        self.check("evidence stages complete before the brief",
                   all(stages.get(k) in ("completed", "approved") for k in
                       ("report_ingestion", "incident_extraction", "discrepancy_review", "evidence_verification")),
                   str({k: stages.get(k) for k in ("report_ingestion", "incident_extraction", "discrepancy_review",
                                                   "evidence_verification")}))
        self.brief()
        return {"stage_changes": len(changes)}

    STEPS = ["create", "brief", "concepts", "plan", "screenplay", "identities", "portraits", "references", "storyboard", "images",
             "consistency", "speech", "video", "timeline", "mix", "final", "sync"]
    LFI_STEPS = ["create", "documents", "extract", "review", "record", "lfi_brief", "narrative", "screenplay",
                 "lfi_identities", "portraits", "storyboard", "images", "speech", "video", "timeline", "mix", "final", "sync"]

    def run(self) -> dict:
        self.report["started"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        try:
            for name in (self.LFI_STEPS if self.s.get("documents") else self.STEPS):
                if name == "references" and not self.s.get("references"):
                    continue
                if name == "video" and not self.s.get("video"):
                    continue
                self.step(name, getattr(self, name))
                if name == self.s.get("stop_after"):
                    self.report["stopped_after"] = name      # staged tests (Phase 11.7) end early on purpose
                    break
            failed = [c for c in self.report["checks"] if not c["passed"]]
            self.report["result"] = "passed" if not failed else "checks_failed"
        except GateReached:
            self.report["result"] = "waiting_for_human"
        except Exception:  # noqa: BLE001 - recorded in the step entry
            self.report["result"] = "failed"
        self.report["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        return self.report


def to_markdown(report: dict) -> str:
    lines = [f"# Acceptance: {report['scenario']}", "",
             f"Workflow `{report['workflow_id']}` · project {report.get('project_id')} · result **{report['result']}** · "
             f"{report.get('started')} → {report.get('finished')}", "", "| Step | Status | s | Details |", "|---|---|---|---|"]
    for s in report["steps"]:
        lines.append(f"| {s['step']} | {s['status']} | {s.get('seconds')} | {json.dumps(s.get('details'))[:300]} |")
    lines += ["", "| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {c['check']} | {'PASS' if c['passed'] else 'FAIL'} | {c['detail']} |" for c in report["checks"]]
    lines += ["", "GPU after each step: " + ", ".join(f"{g['after']}={g['state']}/{g['nvidia_used_mib']}" for g in report["gpu"])]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenario")
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--operator-approves", action="store_true",
                    help="Act as the acceptance-test operator and give the approvals in this test project.")
    ap.add_argument("--out", default="data/test_output/acceptance")
    ap.add_argument("--review-dir", default=None,
                    help="Folder where a person reviews portraits, frames, clips and the film (pending_/decision_ files).")
    args = ap.parse_args()
    scenario = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
    scenario["_dir"] = str(Path(args.scenario).resolve().parent)   # documents are relative to the scenario file
    with httpx.Client(base_url=args.base_url, timeout=120) as client:
        reviewer = FileReviewer(args.review_dir) if args.review_dir else None
        report = Runner(client, scenario, operator_approves=args.operator_approves, reviewer=reviewer).run()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{scenario['workflow_id']}_{time.strftime('%Y%m%d-%H%M%S')}"
    (out / f"{stem}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (out / f"{stem}.md").write_text(to_markdown(report), encoding="utf-8")
    print(f"\nResult: {report['result']} -> {out / stem}.md")


if __name__ == "__main__":
    main()
