"""Step 4 sections 4.1–4.3: the rights argument (RA-1).

4.1 the rights at stake: every right of the register screened in one table;
4.2 is the interference justified? the argument for each engaged right, with the steps shared by every
    right (A1–A3: legality, aim, suitability) at the top, then B1–B6 and open points;
4.3 the rights taken together: C1–C2 and the positions at a glance.

Each step is a determination with reasons, sources, evidence, an optional dissent, and the name and
date of the person who records it. Recording stores what the determination relied on: a later change
to those facts marks it out of date. The tool never weighs and never concludes 'proportionate'.
"""
from __future__ import annotations

import streamlit as st

from digcon import argument as ra
from digcon.domain.enums import MitigationHierarchy, label
from digcon.domain.models import Determination

from .. import state
from ..labels import ARGUMENT_TITLE, CROSS_TITLE, MITIGATION_TITLE, REVIEW_TITLE, RISKS_TITLE, SCREENING_TITLE

EXTRA = {  # step -> [(field, label, help)]
    "B1": [("holders", "Whose right: the holders in this use", "Applicants, claimants, pupils, patients: name them concretely.")],
    "B2": [("persons", "Persons affected and their position towards the deployer",
            "Dependency, no way to opt out, power asymmetry. Link to the groups identified in 1.3.")],
    "B5": [("conditions", "Measures that must stay in place during use",
            "Required when the guarantees are adequate only with conditions. Each becomes a condition of the position.")],
}
FUNCTION = {
    MitigationHierarchy.AVOID: "necessity — avoids or narrows the interference",
    MitigationHierarchy.MITIGATE: "safeguard — reduces likelihood or severity",
    MitigationHierarchy.RESTORE: "remedy — restores the position of the persons affected",
    MitigationHierarchy.COMPENSATE: "remedy — compensates; does not reduce the interference",
}
BADGE = {ra.NOT_ENGAGED: "gray", ra.CLEAR: "green", ra.CONDITIONS: "blue", ra.INCOMPLETE: "violet",
         ra.STOP_EXCLUDED: "violet", ra.REVISION: "orange", ra.STOP_PENDING: "red", ra.STOP_CONFIRMED: "red"}
LIST_FIELDS = ("sources", "evidence")


def badge(position: str) -> str:
    return f":{BADGE[position]}-badge[{ra.LABELS[position]}]"


# -- storage -------------------------------------------------------------------------------


def _bucket(scope: str, create: bool = False) -> dict | None:
    arg = state.store().setdefault("argument", {"schema_version": 1, "system": {}, "rights": {}, "cross": {}})
    if scope == "SYSTEM":
        return arg.setdefault("system", {})
    if scope == "CROSS":
        return arg.setdefault("cross", {})
    rights = arg.setdefault("rights", {})
    if scope not in rights:
        if not create:
            return None
        rights[scope] = {"steps": {}, "open_points": ""}
    return rights[scope].setdefault("steps", {})


def _stored(scope: str, step: str) -> dict:
    bucket = _bucket(scope)
    return dict((bucket or {}).get(step) or {})


def _key(scope, step, field):
    return f"w.arg.{scope}.{step}.{field}"


def _sync(scope: str, step: str) -> None:
    data = _stored(scope, step)
    ss = st.session_state
    for field in ("code", "reasons", *LIST_FIELDS, "dissent", "dissent_by", "author", "date"):
        k = _key(scope, step, field)
        if k not in ss:
            continue
        value = ss[k] or ""
        data[field] = [v.strip() for v in value.splitlines() if v.strip()] if field in LIST_FIELDS else value
    extra = dict(data.get("extra") or {})
    for field, *_ in EXTRA.get(step, []):
        k = _key(scope, step, f"extra.{field}")
        if k in ss:
            extra[field] = ss[k] or ""
    data["extra"] = {k: v for k, v in extra.items() if v}
    record = Determination.model_validate(data).model_dump(mode="json")
    if record == Determination().model_dump(mode="json"):
        (_bucket(scope) or {}).pop(step, None)
        return
    _bucket(scope, create=True)[step] = record


def record_group(cfg, pairs: list[tuple[str, str]], group: str) -> None:
    """One signature for a page: record every determination of ``pairs`` that is not yet recorded on the present facts.

    Each one keeps its own fingerprint, so a later change still marks only the steps it touches out of date.
    """
    ss = st.session_state
    author = (ss.get(f"w.arg.sign.{group}.author") or "").strip()
    day = (ss.get(f"w.arg.sign.{group}.date") or "").strip()
    incomplete, done = [], 0
    for scope, step in pairs:
        _sync(scope, step)
        data = (_bucket(scope) or {}).get(step)
        if not data or not data.get("code"):
            incomplete.append(f"{cfg.argument.step(step).title} (determination)")
            continue
        if ra.read_step(state.assessment(), cfg, scope, step).status == ra.CURRENT:
            continue  # already recorded on the present facts
        data.update(author=author, date=day)
        _bucket(scope, create=True)[step] = Determination.model_validate(data).model_dump(mode="json")
        current = state.assessment()
        missing = ra.missing_fields(cfg, step, ra._record(current, scope, step))
        if missing:
            incomplete.append(f"{cfg.argument.step(step).title} ({', '.join(missing)})")
            continue
        rec = _bucket(scope)[step]
        signature = ra.fingerprint(current, cfg, scope, step)
        snapshot = {k: v for k, v in rec.items() if k != "history"}
        snapshot["fingerprint"] = signature
        rec["history"] = [*rec.get("history", []), snapshot]
        rec["fingerprint"] = signature
        done += 1
    sync_derived_answers(cfg)
    if incomplete:
        ss[f"arg.msg.{group}"] = (f"Recorded {done}. " if done else "") + "Still to complete: " + "; ".join(incomplete) + "."


def sign_row(cfg, pairs: list[tuple[str, str]], group: str, label: str) -> None:
    """Recorded by, date and one button for every step of the page. Pre-filled with the last signer."""
    last = [r for r in (_stored(s, t) for s, t in pairs) if r.get("author")]
    state.seed(f"w.arg.sign.{group}.author", last[-1]["author"] if last else "")
    state.seed(f"w.arg.sign.{group}.date", last[-1]["date"] if last else "")
    open_steps = [t for s, t in pairs if ra.read_step(state.assessment(), cfg, s, t).status != ra.CURRENT]
    with st.container(border=True):
        st.caption(f"{len(open_steps)} step(s) to record." if open_steps else "Every step is recorded on the present facts.")
        c1, c2, c3 = st.columns([2, 2, 3], vertical_alignment="bottom")
        c1.text_input("Recorded by", key=f"w.arg.sign.{group}.author")
        c2.text_input("Date (YYYY-MM-DD)", key=f"w.arg.sign.{group}.date")
        c3.button(label, key=f"arg.record.{group}", on_click=record_group, args=(cfg, pairs, group),
                  type="primary" if open_steps else "secondary")
        msg = st.session_state.pop(f"arg.msg.{group}", None)
        if msg:
            st.warning(msg)


# -- C32 and C33: answered from the argument -----------------------------------------------

DERIVED = "Derived from the argument per right (4.2)."


def sync_derived_answers(cfg) -> None:
    """C32 (necessity) and C33 (proportionality) are no longer asked: they carry the argument's reasons.

    An answer a person wrote earlier is kept as it is; only absent or derived answers are written.
    """
    current = state.assessment()
    answers = state.store()["answers"]
    for qid, value in ra.derived_answers(current, cfg).items():
        existing = answers.get(qid)
        if existing is not None and existing.get("detail") != DERIVED:
            continue
        if value is None:
            answers.pop(qid, None)
        else:
            answers[qid] = {"question_id": qid, "state": None, "value": value, "detail": DERIVED, "evidence_refs": []}


# -- one determination ---------------------------------------------------------------------


def status_line(cfg, scope: str, step: str) -> str:
    r = ra.read_step(state.assessment(), cfg, scope, step)
    stored = _stored(scope, step)
    if r.status == ra.CURRENT:
        return ":green-badge[:material/check: Recorded]"
    if r.status == ra.STALE:
        return ":orange-badge[Out of date — the facts changed since it was recorded]"
    if stored.get("fingerprint"):
        return ":orange-badge[Edited — record it again]"
    return ":gray-badge[Not recorded]"


def step_box(cfg, scope: str, step: str) -> None:
    """One step in a collapsible box: open while it needs work, closed once recorded and current."""
    spec = cfg.argument.step(step)
    reading = ra.read_step(state.assessment(), cfg, scope, step)
    opt = spec.option(reading.code) if reading.code else None
    summary = opt.label if (opt and reading.status == ra.CURRENT) else {
        ra.STALE: "out of date", ra.MISSING: "to determine"}.get(reading.status, "")
    mark = "✓" if reading.status == ra.CURRENT else "●"
    with st.expander(f"{mark} {spec.title} — {summary}", expanded=reading.status != ra.CURRENT):
        determination(cfg, scope, step)


def determination(cfg, scope: str, step: str, *, compact: bool = False) -> None:
    spec = cfg.argument.step(step)
    stored = _stored(scope, step)
    st.markdown(f"**{spec.question}**  {status_line(cfg, scope, step)}")
    with st.expander("Guidance for this step"):
        st.markdown(spec.note)
        st.caption(f"Common mistake: {spec.mistake}")
        st.caption(f"Example: {spec.example}")
    codes = [""] + [o.code for o in spec.options]
    names = {"": "Not yet determined", **{o.code: o.label for o in spec.options}}
    state.seed(_key(scope, step, "code"), stored.get("code") or "")
    for field in ("reasons", "dissent", "dissent_by", "author", "date"):
        state.seed(_key(scope, step, field), stored.get(field) or "")
    for field in LIST_FIELDS:
        state.seed(_key(scope, step, field), "\n".join(stored.get(field) or []))
    for field, *_ in EXTRA.get(step, []):
        state.seed(_key(scope, step, f"extra.{field}"), (stored.get("extra") or {}).get(field, ""))
    st.selectbox("Determination", codes, key=_key(scope, step, "code"), format_func=names.get,
                 on_change=_sync, args=(scope, step))
    st.text_area("Reasons", key=_key(scope, step, "reasons"), on_change=_sync, args=(scope, step), height=80,
                 help="Why this determination, in your words. A conclusion without reasons does not complete the step.")
    for field, name, help_ in EXTRA.get(step, []):
        if field == "conditions" and st.session_state[_key(scope, step, "code")] != "ADEQUATE_WITH_CONDITIONS":
            continue
        st.text_area(name, key=_key(scope, step, f"extra.{field}"), help=help_, on_change=_sync, args=(scope, step), height=68)
    if not compact:
        c1, c2 = st.columns(2)
        c1.text_area("Sources — one per line", key=_key(scope, step, "sources"), on_change=_sync, args=(scope, step),
                     height=68, help="Provisions, Charter Explanations, case law, guidance.")
        c2.text_area("Evidence — one per line", key=_key(scope, step, "evidence"), on_change=_sync, args=(scope, step),
                     height=68, help="Documents, tests, stakeholder input, answers in this assessment.")
        with st.expander("Dissent (optional)", expanded=bool(stored.get("dissent"))):
            st.caption("A different view within the team stays on record and is shown in the report. It does not change the position.")
            st.text_area("Dissenting view", key=_key(scope, step, "dissent"), on_change=_sync, args=(scope, step), height=68)
            st.text_input("Author of the dissent", key=_key(scope, step, "dissent_by"), on_change=_sync, args=(scope, step))
    if stored.get("history"):
        with st.expander(f"Earlier determinations ({len(stored['history'])})"):
            for h in reversed(stored["history"]):
                st.caption(f"{h.get('date')} · {h.get('author')} · {names.get(h.get('code'), h.get('code'))} — {h.get('reasons')}")


# -- 4.1 rights at stake (screening) -------------------------------------------------------

SCREEN = {"": "To screen", "ENGAGED": "Engaged", "NOT_ENGAGED": "Not engaged", "UNDETERMINED": "Cannot yet tell"}


def _row_evidence(current, card) -> str:
    """What the evidence step says about this right: the register, and any API suggestion awaiting a person."""
    bits = []
    if card.risk_id and card.risk_id in current.risks:
        bits.append(f"in the risk register ({card.risk_id})")
    suggestion = current.api_risk_suggestions.get(card.risk_id) if card.risk_id else None
    if suggestion is not None and suggestion.decision.value == "PENDING":
        bits.append(f"API suggests: {suggestion.relevance.value.replace('_', ' ').lower()}")
    return " · ".join(bits)


def _record_screening(cfg) -> None:
    ss = st.session_state
    author = (ss.get("w.arg.screening.author") or "").strip()
    day = (ss.get("w.arg.screening.date") or "").strip()
    incomplete = []
    for card in cfg.argument.rights:
        _sync(card.id, "S0")
        data = (_bucket(card.id) or {}).get("S0")
        if not data or not data.get("code"):
            continue
        current = state.assessment()
        if ra.read_step(current, cfg, card.id, "S0").status == ra.CURRENT:
            continue  # already recorded on the present facts
        data.update(author=author, date=day)
        _bucket(card.id, create=True)["S0"] = Determination.model_validate(data).model_dump(mode="json")
        current = state.assessment()
        missing = ra.missing_fields(cfg, "S0", ra._record(current, card.id, "S0"))
        if missing:
            incomplete.append(f"{short_title(card)} ({', '.join(missing)})")
            continue
        rec = _bucket(card.id)["S0"]
        signature = ra.fingerprint(current, cfg, card.id, "S0")
        snapshot = {k: v for k, v in rec.items() if k != "history"}
        snapshot["fingerprint"] = signature
        rec["history"] = [*rec.get("history", []), snapshot]
        rec["fingerprint"] = signature
    sync_derived_answers(cfg)
    if incomplete:
        ss["arg.msg.screening"] = "Not recorded: " + "; ".join(incomplete) + "."


def render_screening(cfg, result) -> None:
    st.markdown(
        "**Which fundamental rights does this use engage?** Go through every right of the register. A right marked "
        "*not engaged* needs a reason: an assessment can hide what it does not examine. Each engaged right is then "
        f"argued in the next section, {ARGUMENT_TITLE}"
    )
    st.caption(cfg.argument.meta.disclaimer)
    current = state.assessment()
    head = st.columns([3, 2, 4, 1])
    for col, text in zip(head, ("Right", "Engaged?", "Reason", "")):
        col.caption(text)
    for card in cfg.argument.rights:
        stored = _stored(card.id, "S0")
        state.seed(_key(card.id, "S0", "code"), stored.get("code") or "")
        state.seed(_key(card.id, "S0", "reasons"), stored.get("reasons") or "")
        reading = ra.read_step(current, cfg, card.id, "S0")
        mark = "✓" if reading.status == ra.CURRENT else ("●" if stored.get("code") else "○")
        c1, c2, c3, c4 = st.columns([3, 2, 4, 1], vertical_alignment="center")
        evidence = _row_evidence(current, card)
        c1.markdown(f"**{short_title(card)}**" + (f"  \n:gray[{evidence}]" if evidence else ""), help=card.protects)
        c2.selectbox("Engaged?", list(SCREEN), key=_key(card.id, "S0", "code"), format_func=SCREEN.get,
                     on_change=_sync, args=(card.id, "S0"), label_visibility="collapsed")
        c3.text_input("Reason", key=_key(card.id, "S0", "reasons"), on_change=_sync, args=(card.id, "S0"),
                      label_visibility="collapsed", placeholder="Why the right is, or is not, engaged")
        c4.markdown(mark, help={"✓": "Recorded", "●": "Not recorded yet", "○": "Not screened"}[mark])
    c1, c2, c3 = st.columns([2, 2, 2], vertical_alignment="bottom")
    last = [r for r in (_stored(c.id, "S0") for c in cfg.argument.rights) if r.get("author")]
    state.seed("w.arg.screening.author", last[-1]["author"] if last else "")
    state.seed("w.arg.screening.date", last[-1]["date"] if last else "")
    c1.text_input("Recorded by", key="w.arg.screening.author")
    c2.text_input("Date (YYYY-MM-DD)", key="w.arg.screening.date")
    c3.button("Record the screening", key="arg.record.screening", on_click=_record_screening, args=(cfg,), type="primary")
    msg = st.session_state.pop("arg.msg.screening", None)
    if msg:
        st.warning(msg)
    engaged = ra.engaged(current, cfg)
    if engaged:
        st.button(f"Next: is the interference justified? ({len(engaged)} right(s) engaged)", key="arg.to.rights",
                  on_click=state.go, args=(ARGUMENT_TITLE,))


# -- 4.2 is the interference justified? (argument per right) -------------------------------


def _card(card) -> None:
    status = ":green-badge[Verified]" if card.status == "VERIFIED" else ":orange-badge[Draft — not yet verified by the research team]"
    with st.expander("About this right " + ("(verified)" if card.status == "VERIFIED" else "(draft guidance)")):
        st.markdown(status)
        st.markdown(f"**What it protects.** {card.protects}")
        st.markdown(f"**Corresponding ECHR provision.** {card.echr}")
        st.markdown(f"**Limitation regime.** {card.regime}")
        st.markdown(f"**Essence.** {card.essence}")
        st.markdown("**Typical interferences in AI uses**\n" + "\n".join(f"- {x}" for x in card.interferences))
        st.markdown("**Questions to ask**\n" + "\n".join(f"- {x}" for x in card.questions))
        st.markdown("**Sources**\n" + "\n".join(f"- {x}" for x in card.sources))
        if card.source_check:
            st.caption(f"Source check: {card.source_check}")
        if card.verified_by:
            st.caption(f"Verified by {card.verified_by} on {card.verified_on}.")


def _evidence(cfg, result, current, card) -> None:
    risk = result.risks.get(card.risk_id) if card.risk_id else None
    if risk:
        initial = label(risk.initial) if risk.initial else "not calibrated"
        residual = label(risk.residual) if risk.residual else "not verified"
        st.caption(f"Evidence from {RISKS_TITLE} ({card.risk_id}): initial risk {initial} · residual {residual}. "
                   "Ratings show the intensity of the interference; they do not decide its justification.")
    elif card.risk_id:
        st.caption(f"{card.risk_id} is not included in {RISKS_TITLE}: no rating is available as evidence.")
    linked = ra.linked_mitigations(current, cfg, card.risk_id)
    if linked:
        st.caption("Measures bearing on this right: " + "; ".join(
            f"{m.mitigation_id} ({FUNCTION[cfg.mitigation(m.mitigation_id).hierarchy]}, {label(m.status)})" for m in linked))


def _open_points_sync(right: str) -> None:
    rights = state.store().setdefault("argument", {}).setdefault("rights", {})
    rights.setdefault(right, {"steps": {}, "open_points": ""})["open_points"] = st.session_state.get(f"w.arg.{right}.open_points") or ""


TRAIL_NAMES = {"A1": "Legality", "A2": "Aim", "A3": "Suitability", "B1": "Context", "B2": "Interference",
               "B3R": "Limitation", "B3E": "Essence", "B4": "Necessity", "B5": "Guarantees", "B6": "Balancing"}


def _trail_mark(reading) -> str:
    if reading.status != ra.CURRENT:
        return "●"
    if reading.effect in ("REVISION", "STOP"):
        return "⚠"
    if reading.effect == "UNDETERMINED":
        return "?"
    return "✓"


def trail(cfg, current, right: str, required: list[str]) -> str:
    """The argument at a glance: ✓ recorded · ⚠ adverse · ? undetermined · ● to do · ○ not reached."""
    parts = []
    for step in ("A1", "A2", "A3", "B1", "B2", "B3R", "B3E", "B4", "B5", "B6"):
        scope = "SYSTEM" if step.startswith("A") else right
        mark = _trail_mark(ra.read_step(current, cfg, scope, step)) if (step.startswith("A") or step in required) else "○"
        parts.append(f"{mark} {TRAIL_NAMES[step]}")
    return " · ".join(parts)


def render_rights(cfg, result) -> None:
    current = state.assessment()
    positions = ra.read(current, cfg, result)
    engaged = ra.engaged(current, cfg)
    if not engaged:
        st.info(f"No right is engaged yet. Decide which rights are at stake in {SCREENING_TITLE}.", icon=":material/info:")
        st.button("Go to the rights at stake", key="arg.to.screening", on_click=state.go, args=(SCREENING_TITLE,))
        return
    state.seed("w.arg.selected", engaged[0])
    if st.session_state["w.arg.selected"] not in engaged:
        st.session_state["w.arg.selected"] = engaged[0]
    right = st.selectbox("Right", engaged, key="w.arg.selected",
                         format_func=lambda r: f"{short_title(cfg.argument.right(r))} — {ra.LABELS[positions.rights[r].position]}")
    card = cfg.argument.right(right)
    pos = positions.rights[right]
    st.subheader(f"Is the interference with {card.title.split(',')[0]} justified?")
    st.caption(card.title)
    st.markdown(f"Position: {badge(pos.position)}")
    st.caption(trail(cfg, current, right, pos.required))
    for item in pos.items:
        st.caption(f"• {item.text}")
    _card(card)
    _evidence(cfg, result, current, card)

    shared_open = any(ra.read_step(current, cfg, "SYSTEM", s).status != ra.CURRENT for s in ra.SYSTEM_STEPS)
    with st.expander("Shared by every right: legality, legitimate aim, suitability (Article 52(1))", expanded=shared_open):
        st.caption("Determined once for the use. Every right's argument relies on them, and the balancing weighs the "
                   "aim as the use actually achieves it.")
        for step in ra.SYSTEM_STEPS:
            step_box(cfg, "SYSTEM", step)
        sign_row(cfg, [("SYSTEM", s) for s in ra.SYSTEM_STEPS], "shared", "Record the shared steps")

    name = card.title.split(',')[0]
    st.markdown(f"**The argument for {name}**")
    steps = [s for s in ("B1", "B2", "B3R", "B3E", "B4", "B5", "B6") if s in pos.required]
    for step in steps:
        step_box(cfg, right, step)
    sign_row(cfg, [(right, s) for s in steps], f"right.{right}", f"Record the argument for {name}")
    hidden = [s for s in ("B4", "B5", "B6") if s not in pos.required]
    if hidden and any(i.ref in ("B3R", "B3E") for i in pos.items):
        st.caption("Necessity, guarantees and balancing are not asked while a limit is at issue: no balancing can "
                   f"justify it. If the legal review in {REVIEW_TITLE} excludes the stop, the argument resumes here.")
    revision_plan(cfg, current, right, pos.position)
    with st.container(border=True):
        st.markdown("**Open points.** What could not be determined, conflicting evidence, disagreement in the team.")
        key = f"w.arg.{right}.open_points"
        state.seed(key, (state.store().get("argument", {}).get("rights", {}).get(right) or {}).get("open_points", ""))
        st.text_area("Open points (optional)", key=key, on_change=_open_points_sync, args=(right,), height=80)
    st.caption(f"Measures and the action plan are in {MITIGATION_TITLE}. A verified measure marks the guarantees and "
               "the balancing out of date: record them again on the changed facts.")


# -- 4.3 the rights taken together ---------------------------------------------------------


def render_cross(cfg, result) -> None:
    current = state.assessment()
    positions = ra.read(current, cfg, result)
    engaged = ra.engaged(current, cfg)
    st.markdown("**The rights taken together.** Two questions that the argument for one right cannot answer alone, "
                "then the position of every right.")
    cross = []
    if len(engaged) >= 2:
        step_box(cfg, "CROSS", "C1")
        cross.append(("CROSS", "C1"))
    else:
        st.caption("Cumulative interference (C1) is asked when two or more rights are engaged.")
    if engaged:
        step_box(cfg, "CROSS", "C2")
        cross.append(("CROSS", "C2"))
        sign_row(cfg, cross, "cross", "Record the rights taken together")
    st.subheader("Positions at a glance")
    rows = []
    for card in cfg.argument.rights:
        p = positions.rights[card.id]
        rows.append(f"| {card.title} | {badge(p.position)} | {'; '.join(i.text for i in p.items) or '—'} |")
    st.markdown("| Right | Position | What sets it |\n|---|---|---|\n" + "\n".join(rows))


# -- revision plan for one right (the revision loop) ---------------------------------------


def _plan_sync(cfg, right: str) -> None:
    ss = st.session_state
    rights = state.store().setdefault("argument", {}).setdefault("rights", {})
    entry = rights.setdefault(right, {"steps": {}, "open_points": ""})
    plan = dict(entry.get("plan") or {})
    for field in ("action", "owner", "due_date", "status"):
        k = f"w.arg.{right}.plan.{field}"
        if k in ss:
            plan[field] = ss[k] or ("PLANNED" if field == "status" else "")
    k = f"w.arg.{right}.plan.measures"
    if k in ss:
        plan["measures"] = list(ss[k] or [])
    entry["plan"] = plan
    # A measure chosen here is activated and linked to this right's risk; it is verified in 4.4.
    from digcon.domain.models import MitigationRecord
    risk_id = cfg.argument.right(right).risk_id
    for mid in plan.get("measures", []):
        stored = state.store()["mitigations"].get(mid, {"mitigation_id": mid})
        record = MitigationRecord.model_validate(stored).model_dump(mode="json")
        record["activated"] = True
        if risk_id:
            record["linked_risk_ids"] = sorted(set(record["linked_risk_ids"]) | {risk_id})
        state.store()["mitigations"][mid] = record
        st.session_state.pop(f"w.mit.{mid}.on", None)


PLAN_STATUS = {"PLANNED": "Planned", "IN_PROGRESS": "In progress", "DONE": "Implemented — verify in 4.4"}


def revision_plan(cfg, current, right: str, position: str) -> None:
    stored = ((state.store().get("argument") or {}).get("rights", {}).get(right) or {}).get("plan") or {}
    if position not in (ra.REVISION, ra.CONDITIONS) and not stored:
        return
    card = cfg.argument.right(right)
    with st.container(border=True):
        st.markdown("**What will change for this right.** Plan the action, link the measures, then verify them in "
                    f"{MITIGATION_TITLE}. A measure verified effective marks the guarantees and the balancing out of "
                    "date: record them again on the changed facts. The position changes only through new determinations.")
        for field in ("action", "owner", "due_date"):
            state.seed(f"w.arg.{right}.plan.{field}", stored.get(field) or "")
        state.seed(f"w.arg.{right}.plan.status", stored.get("status") or "PLANNED")
        state.seed(f"w.arg.{right}.plan.measures", list(stored.get("measures") or []))
        st.text_area("What will be done", key=f"w.arg.{right}.plan.action", on_change=_plan_sync, args=(cfg, right), height=68,
                     help="A concrete change to the use: narrower scope, fewer data, a human review route, a redesign.")
        c1, c2, c3 = st.columns(3)
        c1.text_input("Owner", key=f"w.arg.{right}.plan.owner", on_change=_plan_sync, args=(cfg, right))
        c2.text_input("Target date (YYYY-MM-DD)", key=f"w.arg.{right}.plan.due_date", on_change=_plan_sync, args=(cfg, right))
        c3.selectbox("Progress", list(PLAN_STATUS), key=f"w.arg.{right}.plan.status", format_func=PLAN_STATUS.get,
                     on_change=_plan_sync, args=(cfg, right))
        own = [m.id for m in cfg.mitigations.mitigations if m.risk_id == card.risk_id]
        others = [m.id for m in cfg.mitigations.mitigations if m.risk_id != card.risk_id]
        names = {m.id: f"{m.id} · {FUNCTION[m.hierarchy].split(' — ')[0]} · {m.measure[:70]}" for m in cfg.mitigations.mitigations}
        st.multiselect("Catalogue measures for this action", own + others, key=f"w.arg.{right}.plan.measures",
                       format_func=names.get, on_change=_plan_sync, args=(cfg, right),
                       help="Measures for this right's risk are listed first. Choosing one activates it and links it to this right.")
        for mid in stored.get("measures") or []:
            rec = current.mitigations.get(mid)
            st.caption(f"{mid}: {label(rec.status) if rec else 'not activated'}")
        st.button(f"Verify the measures in {MITIGATION_TITLE}", key=f"arg.plan.go.{right}", on_click=state.go,
                  args=(MITIGATION_TITLE,))


# -- the rights at stake, always in view (sidebar) -----------------------------------------


def short_title(card) -> str:
    """'Article 21, non-discrimination' -> 'Art. 21 · non-discrimination'."""
    head, _, rest = card.title.partition(", ")
    return head.replace("Article", "Art.") + (f" · {rest}" if rest else "")


def _open_right(right: str) -> None:
    st.session_state["w.arg.selected"] = right
    state.go(ARGUMENT_TITLE)


def rights_box(cfg, result) -> None:
    """The question of the assessment, in view on every page: the rights at stake and their positions."""
    current = state.assessment()
    positions = ra.read(current, cfg, result)
    engaged = ra.engaged(current, cfg)
    screened = sum(1 for c in cfg.argument.rights if ra.current_code(current, cfg, c.id, "S0"))
    with st.container(border=True):
        st.markdown("**Rights at stake**")
        if not engaged:
            st.caption(f"{screened} of {len(cfg.argument.rights)} rights screened, none engaged yet.")
            st.button("Screen the rights", key="box.screen", on_click=state.go, args=(SCREENING_TITLE,),
                      type="tertiary", icon=":material/arrow_forward:")
            return
        for right in engaged:
            card = cfg.argument.right(right)
            st.button(f"{short_title(card)}  {badge(positions.rights[right].position)}", key=f"box.{right}",
                      on_click=_open_right, args=(right,), type="tertiary", width="stretch")
        if screened < len(cfg.argument.rights):
            st.caption(f"{len(cfg.argument.rights) - screened} rights still to screen.")
