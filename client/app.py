"""Streamlit client for NoteVault REST API."""
from __future__ import annotations

import os

import httpx
import streamlit as st

API_BASE = os.environ.get(
    "NOTEVAULT_API_URL",
    "https://notevault-production-472554ab.up.railway.app/api/v1",
)

st.set_page_config(page_title="NoteVault", layout="wide")

if "access_token" not in st.session_state:
    st.session_state.access_token = ""
if "refresh_token" not in st.session_state:
    st.session_state.refresh_token = ""
if "username" not in st.session_state:
    st.session_state.username = ""


def _api_request(method: str, path: str, **kwargs: object) -> httpx.Response:
    headers = dict(kwargs.pop("headers", {}) or {})  # type: ignore[arg-type]
    if st.session_state.access_token:
        headers["Authorization"] = f"Bearer {st.session_state.access_token}"
    resp = httpx.request(method, f"{API_BASE}{path}", headers=headers, timeout=10.0, **kwargs)  # type: ignore[arg-type]
    if resp.status_code == 401 and st.session_state.refresh_token:
        ref = httpx.post(
            f"{API_BASE}/auth/refresh",
            json={"refresh_token": st.session_state.refresh_token},
            timeout=10.0,
        )
        if ref.status_code == 200:
            data = ref.json()
            st.session_state.access_token = data["access_token"]
            st.session_state.refresh_token = data["refresh_token"]
            headers["Authorization"] = f"Bearer {st.session_state.access_token}"
            resp = httpx.request(method, f"{API_BASE}{path}", headers=headers, timeout=10.0, **kwargs)  # type: ignore[arg-type]
    return resp


st.title("NoteVault")

if not st.session_state.access_token:
    tab_login, tab_reg = st.tabs(["Login", "Register"])
    with tab_login:
        u = st.text_input("Username", key="login_user")
        p = st.text_input("Password", type="password", key="login_pass")
        if st.button("Sign in", type="primary"):
            r = httpx.post(
                f"{API_BASE}/auth/login",
                data={"username": u, "password": p},
                timeout=10.0,
            )
            if r.status_code == 200:
                tok = r.json()
                st.session_state.access_token = tok["access_token"]
                st.session_state.refresh_token = tok["refresh_token"]
                st.session_state.username = u
                st.rerun()
            else:
                st.error(r.text)
    with tab_reg:
        ru = st.text_input("New username", key="reg_user")
        rp = st.text_input("New password", type="password", key="reg_pass")
        if st.button("Create account"):
            r = httpx.post(
                f"{API_BASE}/auth/register",
                json={"username": ru, "password": rp},
                timeout=10.0,
            )
            if r.status_code == 201:
                st.success("Account created. Switch to Login.")
            else:
                st.error(r.text)
    st.stop()

with st.sidebar:
    st.text(f"Signed in as: {st.session_state.username}")
    if st.button("Logout"):
        _api_request("POST", "/auth/logout", json={"refresh_token": st.session_state.refresh_token})
        st.session_state.access_token = ""
        st.session_state.refresh_token = ""
        st.rerun()

tab_notes, tab_search, tab_tags = st.tabs(["Notes", "Semantic Search", "Tags"])

with tab_notes:
    col_l, col_r = st.columns([1.2, 1.0], gap="large")
    with col_l:
        st.subheader("Create note")
        title = st.text_input("Title")
        content = st.text_area("Content", height=120)
        tags_raw = st.text_input("Tags (comma-separated)")
        pinned = st.checkbox("Pinned")
        if st.button("Save note", type="primary"):
            tag_list = [t.strip() for t in tags_raw.split(",") if t.strip()]
            r = _api_request(
                "POST",
                "/notes",
                json={"title": title, "content": content, "tags": tag_list, "pinned": pinned},
            )
            if r.status_code == 201:
                st.success("Note saved.")
                st.rerun()
            else:
                st.error(r.text)

    with col_r:
        st.subheader("Your notes")
        q_kw = st.text_input("Filter keyword")
        params: dict[str, object] = {"limit": 50}
        if q_kw:
            params["q"] = q_kw
        res = _api_request("GET", "/notes", params=params)
        if res.status_code == 200:
            items = res.json()["items"]
            for n in items:
                with st.expander(f"{n['title']}  [{', '.join(n['tags'])}]"):
                    st.write(n["content"])
                    c1, c2 = st.columns(2)
                    if c1.button("Suggest tags", key=f"sug_{n['id']}"):
                        sr = _api_request("GET", f"/notes/{n['id']}/suggest-tags")
                        if sr.status_code == 200:
                            st.write(sr.json())
                    if c2.button("Delete", key=f"del_{n['id']}"):
                        _api_request("DELETE", f"/notes/{n['id']}")
                        st.rerun()

with tab_search:
    sq = st.text_input("Semantic query", placeholder="e.g. ideas for the thesis defense")
    hybrid = st.checkbox("Hybrid (semantic + keyword)", value=True)
    if st.button("Search", type="primary") and sq:
        sr = _api_request("GET", "/notes/search/semantic", params={"q": sq, "hybrid": hybrid})
        if sr.status_code == 200:
            for hit in sr.json():
                st.markdown(f"**{hit['note']['title']}** (score: {hit['score']:.4f})")
                st.caption(hit["note"]["content"][:200])

with tab_tags:
    tr = _api_request("GET", "/tags")
    if tr.status_code == 200:
        st.dataframe(tr.json(), use_container_width=True, hide_index=True)
