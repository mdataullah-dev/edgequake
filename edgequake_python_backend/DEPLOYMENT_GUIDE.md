# EdgeQuake Python Backend — Deployment Guide

Use this guide to install dependencies, start the server, and open the API docs on a new machine or after a clean clone.

---

## 1. Folder to use

Open a terminal and go to the Python backend root:

```text
C:\Users\ACER\Documents\edgequake\edgequake_python_backend
```

Or from the repo root:

```bash
cd edgequake_python_backend
```

---

## 2. Install dependencies

From inside `edgequake_python_backend`, run **one** of:

```bash
pip install -e .
```

or, if you use `requirements.txt`:

```bash
pip install -r requirements.txt
pip install -e . --no-deps
```

Recommended: `pip install -e .` so the `edgequake` package is installed in editable mode and all dependencies from `pyproject.toml` are installed.

---

## 3. Start the server

From the same folder (`edgequake_python_backend`), run **one** of:

**Option A — Auto port (recommended)**  
Picks the first free port among 8080, 8081, 8765:

```bash
python run_server.py
```

**Option B — Fixed port 8080**

```bash
python -m uvicorn edgequake.api.app:create_app --factory --host 127.0.0.1 --port 8080
```

**Option C — Module entry point (uses `HOST` and `PORT` from env, default 0.0.0.0:8080)**

```bash
python -m edgequake
```

Leave the terminal open while the server is running. Stop with **Ctrl+C**.

---

## 4. Open Swagger API documentation

With the server running:

- **If using port 8080:**  
  **http://127.0.0.1:8080/docs**

- **If using port 8081:**  
  **http://127.0.0.1:8081/docs**

- **If using port 8765:**  
  **http://127.0.0.1:8765/docs**

When you use `python run_server.py`, the terminal will print the exact URL (e.g. `http://127.0.0.1:8080/docs`).

---

## Quick reference

| Step            | Command / URL |
|-----------------|----------------|
| Go to folder    | `cd edgequake_python_backend` |
| Install deps    | `pip install -e .` |
| Start server    | `python run_server.py` |
| Swagger UI      | **http://127.0.0.1:8080/docs** (or 8081 / 8765 if that port was used) |
| Health check    | **http://127.0.0.1:8080/health** |

---

## Optional: Clean up ports (Windows)

If something is left listening on 8080, 8081, or 8765:

```powershell
netstat -ano | findstr ":8080 :8081 :8765"
```

Then, for each PID in the last column:

```powershell
taskkill /PID <PID> /F
```

Replace `<PID>` with the number from the output.
