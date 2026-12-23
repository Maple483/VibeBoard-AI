# VibeBoard AI

VibeBoard AI is a local visual discovery app. Choose interests to personalize Home, browse the full gallery in Explore, and organize images into moodboards. Your interests, likes, and moodboards belong to a single demo user and persist in SQLite.

## Run locally

Install Python 3.10 or newer and Node.js 20 or newer with npm. Run these commands from the repository root in two terminals.

### Terminal 1 · API (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

For macOS or Linux, use:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Terminal 2 · Website (Windows PowerShell)

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

On macOS or Linux, use `npm` in place of `npm.cmd`. Open [http://localhost:5173](http://localhost:5173). Interactive API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

The API initializes and seeds `backend/vibeboard.sqlite3` on startup. To use a different database, set `VIBEBOARD_DB` to a file path before starting the API. Vite forwards `/api` requests to FastAPI.

## Try the main flows

1. Choose one or more interests and select **Build my feed**. Home shows images in those categories.
2. Use Explore or the search bar to find images across the gallery. Search matches titles and categories.
3. Select a heart to like an image. Select it again to unlike it.
4. Select the bookmark on an image to choose or create a moodboard. Open the board under **Moodboards** and use the remove button on an image to take it out of the board.
5. Refresh the page and check that your choices are still saved. Use **Interests** to update your feed.

To check the frontend production build, run `npm.cmd run build` inside `frontend` (or `npm run build` on macOS/Linux).

## Project layout

- `frontend/src` contains the React interface, Tailwind styles, and REST client.
- `backend/main.py` starts FastAPI and initializes SQLite. `backend/routes` contains the image, interest, like, and moodboard endpoints.
- `backend/gallery.json` catalogs 36 bundled photos across six categories. Each image card links to its source on Pexels. The photos are available under the [Pexels License](https://www.pexels.com/license/).
