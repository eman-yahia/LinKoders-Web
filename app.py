import csv
import html
import os
import streamlit as st
from Registration import create_user, check_dupacc, login

COURSE_CODES = ("111", "112", "252", "211")
COURSE_LABELS = {"111": "CSAI 111", "112": "CSAI 112", "252": "CSAI 252", "211": "SCH211"}
ACCOUNTS_FILE, TEAMS_FILE, REQUESTS_FILE = "Accounts.csv", "Teams.csv", "Requests.csv"
TEAMS_HEADER = ["ID", "Name", "Subject", "section", "Number of members", "Leader email", "Leader ID", "Member 2 Email", "Member 2 ID", "Member 3 Email", "Member 3 ID", "Member 4 Email", "Member 4 ID"]
REQUESTS_HEADER = ["Team ID", "Team Name", "Subject", "Section", "Members", "Student Name", "Student Email", "Student ID", "Status"]
EMPTY_MARKERS = ("", "-", "none", "n/a", "null", "empty")
MEMBER_SLOTS = ((5, 6), (7, 8), (9, 10), (11, 12))

def pad_row(r, n): return r + [""] * max(0, n - len(r))
def extract_code(s): return next((c for c in COURSE_CODES if c in s.strip()), None)
def course_matches(s, code): return code in s.strip()
def same_course(a, b):
    ca, cb = extract_code(a), extract_code(b)
    return ca == cb if (ca and cb) else a.strip().lower() == b.strip().lower()
def fmt_course(s):
    c = extract_code(s)
    return COURSE_LABELS[c] if c else s.strip()
def filled(e, i): return e.strip().lower() not in EMPTY_MARKERS or i.strip().lower() not in EMPTY_MARKERS
def count_members(r): return sum(1 for e, i in MEMBER_SLOTS if filled(pad_row(r, 13)[e], pad_row(r, 13)[i]))

def parse_cap(r):
    p = pad_row(r, 13)
    cnt, raw, mx = count_members(p), p[4].strip(), 4
    if "/" in raw and len(parts := raw.split("/")) == 2 and parts[1].strip().isdigit() and 2 <= int(parts[1].strip()) <= 4:
        mx = int(parts[1].strip())
    elif raw.isdigit() and 2 <= int(raw) <= 4:
        mx = int(raw)
    return cnt, max(mx, min(cnt, 4))

def badge_info(cnt, mx):
    left = mx - cnt
    return ("Full", "#FF6B6B") if left <= 0 else (("1 Spot Left", "#FBBF24") if left == 1 else ("Open", "#1DEEA8"))

def read_csv(path, header):
    if not os.path.exists(path):
        return [list(header)]
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        return [r for r in csv.reader(f) if any(c.strip() for c in r)] or [list(header)]

def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(rows)

def find_account(query="", email="", sid=""):
    q, ql, el, s = query.strip(), query.strip().lower(), email.strip().lower(), sid.strip()
    try:
        with open(ACCOUNTS_FILE, newline="", encoding="utf-8-sig") as f:
            rdr = csv.reader(f); next(rdr, None)
            for row in rdr:
                if len(row) < 3: continue
                re, ri = row[1].strip().lower(), row[2].strip()
                if (q and (re == ql or ri == q)) or (not q and re == el and ri == s):
                    return {"name": row[0].strip(), "email": row[1].strip(), "id": ri}
    except FileNotFoundError:
        if q: raise
    return None

def user_role(row, user):
    em, sid, p = user["email"].strip().lower(), user["id"].strip(), pad_row(row, 13)
    return next((role for role, (e, i) in zip(("Leader", "Member", "Member", "Member"), MEMBER_SLOTS) if p[e].strip().lower() == em and p[i].strip() == sid), "")

def student_team_in_course(rows, em, sid, subj):
    el, s = em.strip().lower(), sid.strip()
    for row in rows[1:]:
        p = pad_row(row, 13)
        if same_course(p[2], subj) and any(p[e].strip().lower() == el and p[i].strip() == s for e, i in MEMBER_SLOTS):
            return p[0].strip()
    return None

def user_team_in_code(code, rows, user):
    for row in rows[1:]:
        p = pad_row(row, 13)
        if course_matches(p[2], code) and (r := user_role(p, user)):
            return p[0].strip(), r
    return None, ""

def gen_team_id(rows):
    ex = {r[0].strip() for r in rows[1:] if r and r[0].strip()}
    mx = 0
    for tid in ex:
        i = len(tid)
        while i > 0 and tid[i - 1].isdigit(): i -= 1
        if i < len(tid): mx = max(mx, int(tid[i:]))
    n = mx + 1
    while f"T{n:03d}" in ex: n += 1
    return f"T{n:03d}"

def load_user_reqs(user):
    pend, hist = {}, []
    if not os.path.exists(REQUESTS_FILE): return pend, hist
    em, sid = user["email"].lower(), user["id"]
    for row in read_csv(REQUESTS_FILE, REQUESTS_HEADER)[1:]:
        p = pad_row(row, 9)
        if p[6].strip().lower() != em or p[7].strip() != sid: continue
        st_val, tid = p[8].strip() or "Pending", p[0].strip()
        info = {"id": tid, "name": p[1].strip(), "subject": p[2].strip(), "section": p[3].strip(), "members": p[4].strip(), "status": st_val}
        if st_val.lower() == "pending": pend[tid] = info
        else: hist.append(info)
    return pend, hist

def leader_pending_map():
    mp = {}
    if not os.path.exists(REQUESTS_FILE): return mp
    for row in read_csv(REQUESTS_FILE, REQUESTS_HEADER)[1:]:
        p = pad_row(row, 9)
        if p[8].strip().lower() not in ("pending", ""): continue
        tid, se, si = p[0].strip(), p[6].strip(), p[7].strip()
        acc = find_account(email=se, sid=si)
        mp.setdefault(tid, []).append({"student_name": p[5].strip() or (acc["name"] if acc else se), "student_email": se, "student_id": si})
    return mp

def mark_reqs(tid, el, sid, new_status, subj=None, new_members=None):
    if not os.path.exists(REQUESTS_FILE): return
    rows, changed = read_csv(REQUESTS_FILE, REQUESTS_HEADER), False
    for idx in range(1, len(rows)):
        rp = pad_row(rows[idx], 9)
        if rp[6].strip().lower() == el and rp[7].strip() == sid and rp[8].strip().lower() in ("pending", ""):
            if rp[0].strip() == tid:
                rp[8], changed = new_status, True
                if new_members: rp[4] = new_members
                rows[idx] = rp
            elif subj and same_course(rp[2], subj):
                rp[8], rows[idx], changed = "Rejected", rp, True
    if changed: write_csv(REQUESTS_FILE, rows)
    def send_request(user, tid, code):
        pend, hist = load_user_reqs(user)
        if tid in pend: return True, "Request is already pending."
        rows = read_csv(TEAMS_FILE, TEAMS_HEADER)
        target = next((pad_row(r, 13) for r in rows[1:] if r and r[0].strip() == tid), None)
        if not target: return False, "Team was not found."
        ex_tid, _ = user_team_in_code(code, rows, user)
        if ex_tid: return False, "You are already in this team." if ex_tid == tid else f"Already in another team ({ex_tid}) for this course."
        pt = next((t["id"] for t in pend.values() if course_matches(t["subject"], code)), None)
        if pt and pt != tid: return False, f"You already have a pending request ({pt}) in this course."
        if any(x["id"] == tid and x["status"].strip().lower() == "rejected" for x in hist):
            return False, "Your previous request to this team was rejected."
        cnt, mx = parse_cap(target)
        if cnt >= mx: return False, "This team is already full."
        r_rows = read_csv(REQUESTS_FILE, REQUESTS_HEADER)
        r_rows.append([tid, target[1].strip(), target[2].strip(), target[3].strip(), f"{cnt}/{mx}", user["name"], user["email"], user["id"], "Pending"])
        write_csv(REQUESTS_FILE, r_rows)
        return True, f"Request sent to {target[1].strip()}!"

def cancel_request(user, tid):
    if not os.path.exists(REQUESTS_FILE): return
    rows, em, sid = read_csv(REQUESTS_FILE, REQUESTS_HEADER), user["email"].lower(), user["id"]
    write_csv(REQUESTS_FILE, [rows[0]] + [r for r in rows[1:] if not ((p := pad_row(r, 9))[0].strip() == tid and p[6].strip().lower() == em and p[7].strip() == sid and p[8].strip().lower() in ("pending", ""))])

def add_member(user, tid, s_email, s_id, s_name, from_req=False):
    if not os.path.exists(TEAMS_FILE): return False, "Teams.csv was not found."
    t_rows = read_csv(TEAMS_FILE, TEAMS_HEADER)
    idx = next((i for i in range(1, len(t_rows)) if t_rows[i] and t_rows[i][0].strip() == tid), None)
    if idx is None: return False, "Team was not found."
    tr = pad_row(t_rows[idx], 13)
    if user_role(tr, user) != "Leader": return False, "Only the team leader can manage members."
    subj, t_name, el, sid = tr[2].strip(), tr[1].strip(), s_email.strip().lower(), s_id.strip()
    ex = student_team_in_course(t_rows, s_email, s_id, subj)
    if ex == tid:
        if from_req: mark_reqs(tid, el, sid, "Accepted")
        return True, f"{s_name} is already in {t_name}."
    if ex:
        if from_req: mark_reqs(tid, el, sid, "Rejected")
        return False, f"Cannot add: {s_name} is already in team {ex} for this course."
    cnt, mx = parse_cap(tr)
    if cnt >= mx: return False, f"{t_name} is already full."
    slot = next(((e, i) for e, i in MEMBER_SLOTS[1:mx] if not filled(tr[e], tr[i])), None)
    if not slot: return False, "No empty slot available."
    tr[slot[0]], tr[slot[1]] = s_email.strip(), sid
    nc = count_members(tr); tr[4] = f"{nc}/{mx}"; t_rows[idx] = tr
    write_csv(TEAMS_FILE, t_rows)
    mark_reqs(tid, el, sid, "Accepted", subj=subj, new_members=f"{nc}/{mx}")
    return True, f"{'Accepted' if from_req else 'Added'} {s_name} to {t_name}! ({nc}/{mx})"

def reject_req(user, tid, s_email, s_id, s_name):
    t_row = next((pad_row(r, 13) for r in read_csv(TEAMS_FILE, TEAMS_HEADER)[1:] if r and r[0].strip() == tid), None)
    if not t_row or user_role(t_row, user) != "Leader": return False, "Only the team leader can manage requests."
    mark_reqs(tid, s_email.strip().lower(), s_id.strip(), "Rejected")
    return True, f"Rejected {s_name}'s request."

def create_team(user, code, name, sec, mx):
    name, sec, mx = name.strip(), sec.strip(), str(mx).strip()
    if not name or not sec: return False, "Enter team name and section."
    if len(name) < 2: return False, "Team name must be at least 2 characters."
    pend, _ = load_user_reqs(user)
    rows = read_csv(TEAMS_FILE, TEAMS_HEADER)
    ex, role = user_team_in_code(code, rows, user)
    if ex: return False, f"Already in team {ex} ({role}) for {COURSE_LABELS[code]}."
    pt = next((t["id"] for t in pend.values() if course_matches(t["subject"], code)), None)
    if pt: return False, f"Cancel your pending request ({pt}) in {COURSE_LABELS[code]} first."
    if any(len(r) >= 3 and course_matches(r[2], code) and r[1].strip().lower() == name.lower() for r in rows[1:]):
        return False, "A team with this name already exists in this course."
    subj = next((r[2].strip() for r in rows[1:] if len(r) >= 3 and course_matches(r[2], code)), COURSE_LABELS[code])
    nid = gen_team_id(rows)
    rows.append([nid, name, subj, sec, f"1/{mx}", user["email"], user["id"], "", "", "", "", "", ""])
    write_csv(TEAMS_FILE, rows)
    return True, f"Team '{name}' ({nid}) created!"
# -------------------- UI --------------------
st.set_page_config(page_title="linKoders", page_icon="</>", layout="centered")
st.markdown("<style>.stApp{background:#041118;color:#F8FAFC;}.lk-card{background:#0C1927;border:1px solid #42616C;border-radius:14px;padding:12px 16px;margin-bottom:8px;}.lk-badge{display:inline-block;padding:2px 10px;border-radius:12px;font-size:12px;font-weight:700;margin-left:8px;}.lk-muted{color:#B8C7D9;font-size:13px;margin-top:4px;}div.stButton>button{border-radius:20px;font-weight:700;}</style>", unsafe_allow_html=True)
st.session_state.setdefault("user", None)
st.session_state.setdefault("flash", None)
esc = lambda v: html.escape(str(v))

def flash(ok, msg): st.session_state.flash = (ok, msg)
def show_flash():
    if st.session_state.flash:
        ok, msg = st.session_state.flash
        (st.success if ok else st.error)(msg)
        st.session_state.flash = None

if not st.session_state.user:
    st.markdown("<div style='text-align:center'><h1 style='color:#1DEEA8;margin-bottom:0'>&lt;/&gt;</h1><h1 style='margin-top:0'>linKoders</h1><p style='color:#B8C7D9'>Find your team and collaborate on exciting projects together</p></div>", unsafe_allow_html=True)
    show_flash()
    nm, em, sid = st.text_input("Name", placeholder="Enter your name"), st.text_input("Email", placeholder="Enter your email"), st.text_input("ID", placeholder="Enter your ID")
    b1, b2 = st.columns(2)
    if b1.button("Log in", type="primary"):
        e, i = em.strip(), sid.strip()
        if not e or not i: st.error("Please enter your email and ID.")
        else:
            try:
                if login(e, i):
                    acc = find_account(email=e, sid=i)
                    st.session_state.user = {"name": nm.strip() or (acc["name"] if acc else "Student"), "email": e, "id": i}
                    st.rerun()
                else: st.error("Invalid email or ID.")
            except Exception as err: st.error(f"Login error: {err}")
    if b2.button("Sign up"):
        n, e, i = nm.strip(), em.strip(), sid.strip()
        if not n or not e or not i: st.error("Please fill in all fields.")
        else:
            try:
                if not check_dupacc(e, i): st.error("This email or ID is already registered.")
                elif create_user(n, e, i):
                    st.session_state.user = {"name": n, "email": e, "id": i}
                    flash(True, "Account created successfully!"); st.rerun()
                else: st.error("Email not recognized. Please try again.")
            except Exception as err: st.error(f"Registration error: {err}")
    st.stop()

user = st.session_state.user
t_rows = read_csv(TEAMS_FILE, TEAMS_HEADER)
pend_reqs, req_hist = load_user_reqs(user)
l_map = leader_pending_map()
my_teams, incoming_n = [], 0
for row in t_rows[1:]:
    p = pad_row(row, 13)
    if (r := user_role(p, user)):
        my_teams.append((p, r))
        if r == "Leader": incoming_n += len(l_map.get(p[0].strip(), []))

sent_n = len(pend_reqs)
sc = "#FBBF24" if incoming_n else "#1DEEA8"
stats = f"Teams: {len(my_teams)} • Sent: {sent_n}" + (f" • Incoming: {incoming_n}" if incoming_n else "")
tl, tr = st.columns([4, 1])
tl.markdown(f"<div class='lk-card' style='display:flex;justify-content:space-between;align-items:center'><div><b style='font-size:20px'>Welcome, {esc(user['name'])}!</b><div class='lk-muted'>ID: {esc(user['id'])} • {esc(user['email'])}</div></div><span class='lk-badge' style='background:#142331;color:{sc}'>{stats}</span></div>", unsafe_allow_html=True)
if tr.button("Log out"): st.session_state.user = None; st.rerun()
if tr.button("↻ Refresh"): st.rerun()
show_flash()

t_browse, t_my, t_req, t_create = st.tabs(["Browse Teams", f"My Teams ({incoming_n} pending)" if incoming_n else "My Teams", f"My Requests ({sent_n})" if sent_n else "My Requests", "Create a Team"])
with t_browse:
    code = st.selectbox("Course", list(COURSE_CODES), format_func=lambda c: COURSE_LABELS[c])
    qk, sk = f"q_{code}", f"s_{code}"
    c_rows = [pad_row(r, 13) for r in t_rows[1:] if course_matches(pad_row(r, 13)[2], code)]
    secs = ["All Sections"] + sorted({p[3].strip() for p in c_rows if p[3].strip()}, key=lambda s: (0, int(s)) if s.isdigit() else (1, s.lower()))
    if st.session_state.get(sk) not in secs: st.session_state[sk] = "All Sections"
    def clr(a=qk, b=sk): st.session_state[a], st.session_state[b] = "", "All Sections"
    fc1, fc2, fc3 = st.columns([3, 2, 1])
    q = fc1.text_input("Search", key=qk, placeholder="Team ID or name (e.g. T001)", label_visibility="collapsed").strip().lower()
    sf = fc2.selectbox("Sec", secs, key=sk, label_visibility="collapsed")
    fc3.button("Clear", on_click=clr)
    u_tid, u_role = user_team_in_code(code, t_rows, user)
    p_tid = next((t["id"] for t in pend_reqs.values() if course_matches(t["subject"], code)), None)
    shown = 0
    for p in c_rows:
        tid, tn, ts = p[0].strip(), p[1].strip(), p[3].strip()
        if (q and q not in tid.lower() and q not in tn.lower()) or (sf != "All Sections" and ts.lower() != sf.lower()): continue
        shown += 1
        cnt, mx = parse_cap(p); bt, bc = badge_info(cnt, mx)
        c1, c2 = st.columns([3, 1])
        c1.markdown(f"<div class='lk-card'><b>{esc(tn)} ({esc(tid)})</b><span class='lk-badge' style='background:#142331;color:{bc}'>{bt}</span><div class='lk-muted'>{esc(fmt_course(p[2]))} • Section {esc(ts)} • Members: {cnt}/{mx}</div></div>", unsafe_allow_html=True)
        rejected = any(x["id"] == tid and x["status"].strip().lower() == "rejected" for x in req_hist)
        with c2:
            if u_tid == tid: st.button("Your Team (Leader)" if u_role == "Leader" else "Already Joined", key=f"b_{tid}", disabled=True)
            elif tid in pend_reqs:
                if st.button("Cancel Request", key=f"b_{tid}"): cancel_request(user, tid); flash(True, f"Canceled request for {tn}."); st.rerun()
            elif u_tid: st.button("In Another Team", key=f"b_{tid}", disabled=True)
            elif p_tid and p_tid != tid: st.button("1 Pending in Course", key=f"b_{tid}", disabled=True)
            elif rejected: st.button("Rejected", key=f"b_{tid}", disabled=True)
            elif cnt >= mx: st.button("Team Full", key=f"b_{tid}", disabled=True)
            elif st.button("Request to Join", key=f"b_{tid}", type="primary"): ok, m = send_request(user, tid, code); flash(ok, m); st.rerun()
    if not c_rows: st.info(f"No teams found for {COURSE_LABELS[code]}.")
    elif not shown: st.info("No teams match your search or section filter.")

with t_my:
    if not my_teams: st.info("You haven't joined any teams yet.")
    for p, role in my_teams:
        tid = p[0].strip(); cnt, mx = parse_cap(p); bt, bc = badge_info(cnt, mx); full = cnt >= mx
        st.markdown(f"<div class='lk-card'><b>{esc(p[1].strip())} ({esc(tid)})</b><span class='lk-badge' style='background:#142331;color:{bc}'>{bt}</span><span class='lk-badge' style='background:#1DEEA8;color:#041118'>{role}</span><div class='lk-muted'>{esc(fmt_course(p[2]))} • Section {esc(p[3].strip())} • Members: {cnt}/{mx}</div></div>", unsafe_allow_html=True)
        if role == "Leader":
            a1, a2 = st.columns([3, 1])
            q_add = a1.text_input("Add", key=f"add_{tid}", placeholder="Team is full" if full else "Add student by email or ID", disabled=full, label_visibility="collapsed")
            if a2.button("Full" if full else "+ Add Student", key=f"ab_{tid}", disabled=full):
                try:
                    stu = find_account(query=q_add) if q_add.strip() else None
                    ok, m = (False, "Enter a student email or ID first.") if not q_add.strip() else ((False, "Student not found in Accounts.csv.") if not stu else add_member(user, tid, stu["email"], stu["id"], stu["name"] or stu["email"]))
                except FileNotFoundError: ok, m = False, "Accounts.csv was not found."
                flash(ok, m); st.rerun()
            inc = l_map.get(tid, [])
            if not inc: st.caption("No pending join requests.")
            else:
                st.markdown(f"**Pending Requests ({len(inc)})**")
                for idx, rq in enumerate(inc):
                    r1, r2, r3 = st.columns([4, 1, 1])
                    r1.write(f"{rq['student_name']} • {rq['student_email']} • ID: {rq['student_id']}")
                    if r2.button("Full" if full else "Accept", key=f"ac_{tid}_{idx}", disabled=full):
                        ok, m = add_member(user, tid, rq["student_email"], rq["student_id"], rq["student_name"], from_req=True); flash(ok, m); st.rerun()
                    if r3.button("Reject", key=f"rj_{tid}_{idx}"):
                        ok, m = reject_req(user, tid, rq["student_email"], rq["student_id"], rq["student_name"]); flash(ok, m); st.rerun()

with t_req:
    if not pend_reqs and not req_hist: st.info("Your team requests will appear here.")
    if pend_reqs:
        st.subheader("Pending Requests")
        for tm in pend_reqs.values():
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"<div class='lk-card'><b>{esc(tm['name'])} ({esc(tm['id'])})</b><div class='lk-muted'>{esc(fmt_course(tm['subject']))} • Section {esc(tm['section'])} • Members: {esc(tm['members'])} • Pending</div></div>", unsafe_allow_html=True)
            if c2.button("Cancel Request", key=f"cn_{tm['id']}"): cancel_request(user, tm["id"]); flash(True, f"Canceled request for {tm['name']}."); st.rerun()
    if req_hist:
        st.subheader("Past Decisions")
        for it in reversed(req_hist):
            col = "#1DEEA8" if it["status"].strip().lower() == "accepted" else "#FF6B6B"
            st.markdown(f"<div class='lk-card'><b>{esc(it['name'])} ({esc(it['id'])})</b><span class='lk-badge' style='background:#142331;color:{col}'>{esc(it['status'])}</span><div class='lk-muted'>{esc(fmt_course(it['subject']))} • Section {esc(it['section'])}</div></div>", unsafe_allow_html=True)

with t_create:
    with st.form("create_form", clear_on_submit=True):
        cc = st.selectbox("Course", list(COURSE_CODES), format_func=lambda c: COURSE_LABELS[c])
        cn, cs = st.text_input("Team Name", placeholder="Enter team name"), st.text_input("Section", placeholder="e.g. 1 or 2")
        cm = st.selectbox("Max Members", ["2", "3", "4"], index=2)
        sub = st.form_submit_button("Create Team", type="primary")
    if sub:
        ok, m = create_team(user, cc, cn, cs, cm); flash(ok, m)
        st.rerun() if ok else show_flash()
