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


class Runner:
    def __init__(self, client, scenario: dict, operator_approves: bool = False, poll: float = 3.0,
                 sleep=time.sleep, log=print, max_wait: float = 1800):
        if not scenario.get("title", "").startswith(PREFIX):
            raise AcceptanceError(f"Scenario titles must start with '{PREFIX}' so test projects are never confused with real ones.")
        self.c, self.s, self.approve_ok = client, scenario, operator_approves
        self.poll, self.sleep, self.log, self.max_wait = poll, sleep, log, max_wait
        self.pid: int | None = None
        self.report = {"scenario": scenario["title"], "workflow_id": scenario["workflow_id"], "steps": [],
                       "checks": [], "gpu": [], "warnings_acknowledged": [], "result": "running"}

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

    def ack(self, path, what):
        """Approve; a 428 means warnings to acknowledge, which the operator does and the report records."""
        r = self.c.post(path, json={})
        if r.status_code == 428:
            self.report["warnings_acknowledged"].append({"what": what, "detail": r.json().get("detail")})
            r = self.c.post(path, json={"acknowledge_warnings": True})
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
        self.approve("images", approve_all)
        return {"queued": queued, "seconds": seconds, "text_cards": made,
                "per_image_s": round(seconds / queued, 1) if queued else None,
                "assets": [a["id"] for a in assets]}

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
        voices = self.get(f"/api/audio/models/{model}/voices")
        ids = [v["id"] for v in voices] or [""]
        assigned = {}
        for n, prof in enumerate(a["profiles"]):     # distinct voices in turn, so speakers can be told apart
            voice = self.s.get("voice") if n == 0 and self.s.get("voice") else ids[n % len(ids)]
            assigned[prof["speaker"]] = voice
            self._req("PUT", self.p(f"/audio/voices/{prof['id']}"),
                      {"model_id": model, "voice": voice, "speed": 1, "volume": 1, "locked": True})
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
        return {"engine": model, "voices": assigned, "lines": len(lines)}

    def video(self):
        """Phase 11: animate some shots and make one lip-sync clip, as the scenario's "video" block asks.

        {"movement": N, "lipsync": 1}. Movement takes the first N non-card shots with an approved frame;
        lip sync takes a dialogue line whose speaker appears in a shot of the same scene (never a narrator)."""
        want = self.s.get("video") or {}
        st = self.get(self.p("/video"))
        blocked = {m: r for m, r in (st.get("unavailable") or {}).items() if r}
        if blocked:
            raise AcceptanceError("Video generation unavailable: " + "; ".join(f"{m}: {r}" for m, r in blocked.items()))
        shots = [s for s in st["shots"] if s["shot_type"] != "text_card" and s["image_asset_id"]]
        lip = None
        if want.get("lipsync"):
            for line in st["lines"]:
                speaker = (line.get("speaker") or "").strip().lower()
                if not speaker or line.get("category") == "narration" or speaker in ("narrator", "voice-over", "voiceover"):
                    continue
                # best face for lip sync: the speaker alone, close; then medium; then any shot showing them
                rank = {"close_up": 0, "extreme_close_up": 0, "medium_close_up": 0, "medium": 1}
                fits = [s for s in shots if s["scene"] == line.get("scene")
                        and any(_same_person(speaker, str(c)) for c in s["characters"])]
                shot = min(fits, key=lambda s: (len(s["characters"]) != 1, rank.get(s["shot_type"], 2)), default=None)
                if shot:
                    lip = (shot, line)
                    break
            self.check("a dialogue shot for lip sync", lip is not None,
                       "" if lip else "no approved dialogue line whose speaker is in a shot of the same scene")
        moving = [s for s in shots if not lip or s["shot_id"] != lip[0]["shot_id"]][: int(want.get("movement", 0))]
        limit = max(self.max_wait, 1200 * (len(moving) + (1 if lip else 0)))
        t = time.monotonic()
        queued = 0
        if moving:
            queued += self.post(self.p("/video/generate"), {"mode": "selected",
                                                            "shot_ids": [s["shot_id"] for s in moving]})["queued"]
            self.wait("movement clips", lambda: self.get(self.p("/video"))["active_jobs"] == 0,
                      interval=max(self.poll, 10), limit=limit)
        if lip:
            queued += self.post(self.p("/video/lipsync"), {"shot_id": lip[0]["shot_id"],
                                                           "speech_asset_id": lip[1]["asset_id"]})["queued"]
            self.wait("lip-sync clip", lambda: self.get(self.p("/video"))["active_jobs"] == 0,
                      interval=max(self.poll, 10), limit=limit)
        seconds = round(time.monotonic() - t, 1)
        st = self.get(self.p("/video"))
        wanted = {s["shot_id"] for s in moving} | ({lip[0]["shot_id"]} if lip else set())
        made = {s["shot_id"]: s for s in st["shots"] if s["shot_id"] in wanted}
        failed = [sid for sid, s in made.items() if not s["clips"]]
        self.check("every video job produced a clip", not failed, ", ".join(failed))

        def approve_clips():
            for s in made.values():
                newest = max((c for c in s["clips"] if c["status"] != "rejected"), key=lambda c: c["variant"], default=None)
                if newest and newest["status"] != "approved":
                    self.post(f"/api/assets/{newest['id']}/approve", {"note": NOTE})
        self.approve("video clips", approve_clips)
        return {"queued": queued, "seconds": seconds, "per_clip_s": round(seconds / queued, 1) if queued else None,
                "movement": [s["shot_id"] for s in moving],
                "lipsync": {"shot": lip[0]["shot_id"], "line": lip[1]["asset_id"]} if lip else None}

    def timeline(self):
        tl = self.post(self.p("/timeline/generate"), {})
        exp = self.s.get("expect") or {}
        self.check("timeline format from the brief", tl["content"]["format"] == exp.get("aspect", tl["content"]["format"]),
                   tl["content"]["format"])
        self.check("timeline has no errors", not tl["validation"]["errors"], "; ".join(tl["validation"]["errors"]))
        self.check("native framing (no crop)", tl["content"]["framing"] == "fill", tl["content"]["framing"])
        if self.s.get("video"):
            used = [c["shot_id"] for c in tl["content"]["clips"] if c.get("video_asset_id") and c.get("use_video", True)]
            self.check("approved clips used in the timeline", bool(used), ", ".join(used))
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
        self.approve("final film", lambda: self.ack(self.p(f"/renders/{job['id']}/approve"), "final film"))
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

    STEPS = ["create", "brief", "concepts", "plan", "screenplay", "identities", "references", "storyboard", "images",
             "consistency", "speech", "video", "timeline", "mix", "final", "sync"]
    LFI_STEPS = ["create", "documents", "extract", "review", "record", "lfi_brief", "narrative", "screenplay",
                 "lfi_identities", "storyboard", "images", "speech", "video", "timeline", "mix", "final", "sync"]

    def run(self) -> dict:
        self.report["started"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        try:
            for name in (self.LFI_STEPS if self.s.get("documents") else self.STEPS):
                if name == "references" and not self.s.get("references"):
                    continue
                if name == "video" and not self.s.get("video"):
                    continue
                self.step(name, getattr(self, name))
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
    args = ap.parse_args()
    scenario = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
    scenario["_dir"] = str(Path(args.scenario).resolve().parent)   # documents are relative to the scenario file
    with httpx.Client(base_url=args.base_url, timeout=120) as client:
        report = Runner(client, scenario, operator_approves=args.operator_approves).run()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{scenario['workflow_id']}_{time.strftime('%Y%m%d-%H%M%S')}"
    (out / f"{stem}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (out / f"{stem}.md").write_text(to_markdown(report), encoding="utf-8")
    print(f"\nResult: {report['result']} -> {out / stem}.md")


if __name__ == "__main__":
    main()
