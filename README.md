# VibeBoard AI

VibeBoard AI is a local visual discovery app for artists. Browse references, get adaptive recommendations, find visually similar images and related tutorials, and organize inspiration into moodboards. The demo user’s interests, likes, and boards persist in SQLite.

## Start the app

Install Python 3.10+ and Node.js 20+ with npm. Run each terminal from the repository root.

### Terminal 1 · FastAPI (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Terminal 2 · React (Windows PowerShell)

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open [http://localhost:5173](http://localhost:5173). Interactive API documentation is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

On macOS or Linux, use `python3 -m venv .venv`, replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`, and use `npm` in place of `npm.cmd`.

The API creates or upgrades `backend/vibeboard.sqlite3` on startup. Existing interests, likes, moodboards, and image IDs are preserved. Set `VIBEBOARD_DB` to a different file path before running the API or the embedding command if you need a separate database. Vite proxies `/api` to FastAPI.

## Generate CLIP embeddings and tags

In a third PowerShell terminal at the repository root, using the same virtual environment and database path:

```powershell
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.6,<3"
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-clip.txt
.\.venv\Scripts\python.exe -m backend.scripts.generate_embeddings
```

On macOS, install directly from `backend/requirements-clip.txt` with the virtual environment’s Python. The encoder uses CPU by default.

The first run requires internet access for the checkpoint and processor files. The model weights are about 605 MB. Hugging Face caches the files for subsequent runs. The API serves the feed and moodboards before generation and never loads the model. [CLIP checkpoint](https://huggingface.co/openai/clip-vit-base-patch32/blob/bfc19449bc6f18c54292b85378cbccc3ad91a24e/model.safetensors)

The command processes the local gallery and stores 512-dimensional unit vectors, image fingerprints, the model name and revision, and suggested tags with cosine scores. Rerun it after adding or replacing an asset. Entries that match the file bytes, model revision, and tag prompts are skipped. Individual unreadable files are reported, and a later run can resume from the images already stored.

## Try similar images

1. Open the site, choose interests if prompted, and click an image in the feed or in a moodboard.
2. Review the larger preview and AI-generated tags. Select a similar image to open its detail. Likes and moodboard saves work from the detail view.
3. To inspect ranking scores, open [the sample similarity endpoint](http://127.0.0.1:8000/api/images/775201/similar?limit=6). It returns up to six other images by cosine similarity. An existing image without an embedding returns an empty list. Its detail view remains available.
4. Use Explore to browse all categories. Search accepts titles, categories, and media. Use Interests to edit the Home feed.

AI tags are suggestions from a controlled list of prompts. Their cosine scores are similarity measurements.

## Add artwork or references

The original 36 photos remain in `backend/gallery.json` under the [Pexels License](https://www.pexels.com/license/). Add a licensed or public-domain asset under `frontend/public`, then append an object to the catalog:

```json
{
  "id": 90000001,
  "title": "Example landscape study",
  "category": "Nature",
  "medium": "Watercolor",
  "url": "/art/example-landscape.png",
  "attribution": "Artist name · License",
  "source_url": "https://example.org/original-artwork"
}
```

Use a unique ID and replace the sample attribution and URL with the artwork’s actual credit, license, and source. Keep the category aligned with the existing interest list. Set the medium to the form of the work, such as Digital Art, Watercolor, Pencil Sketch, Concept Art, or Landscape Painting. Restart the API or rerun the generator to seed the new entry.


## Related tutorials

Open an image in Home, Explore, or a moodboard. In **Related tutorials**, review the notice and select **Show tutorials**. The panel appears beside the artwork on desktop and below it on mobile. Try **Somewhere in the mountains** for a curated watercolor or acrylic lesson. **Open on YouTube** opens a specific video in a new tab.

The demo works with no API key. The curated catalog contains direct videos verified against public YouTube metadata. YouTube may later remove a video or restrict it by region. Thumbnails and watch pages need internet access.

### Enable live YouTube search

1. In [Google Cloud Console](https://console.cloud.google.com/), create or select a project. Enable [YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com).
2. Open **APIs & Services → Credentials → Create credentials → API key**. Under **API restrictions**, restrict the key to YouTube Data API v3. [Google setup guide](https://developers.google.com/youtube/data/getting-started)
3. At the repository root, create the backend settings file if it does not already exist.

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   notepad .env
   ```

4. Replace the placeholder in `YOUTUBE_API_KEY=your_youtube_api_key_here` with your key, save the file, and restart FastAPI. You can also set `YOUTUBE_API_KEY` in the backend terminal environment before starting it. The environment variable takes precedence.
5. Open an image’s tutorials. When matching live results are available, the panel shows **YouTube search results**. To return to the no-key demo, clear the key from the environment and either remove its value from `.env` or leave the placeholder. Restart FastAPI.

For a direct API check, open [the mountain image’s tutorial endpoint](http://127.0.0.1:8000/api/images/1366919/tutorials). It returns up to three videos and a `source` of `youtube`, `curated`, or `null`. The `youtube_status` field indicates whether live search is available, disabled, or temporarily unavailable.

### How matching and caching work

- `backend/routes/tutorials.py` reads existing artwork metadata and current CLIP tags. Searches prioritize the medium and technique, then include the subject and style where space permits.
- `backend/tutorials/matching.py` ranks the independent curated catalog using matches in the title and editorial description. A specified art medium must match, and technique matches take priority over subject and style. The UI labels the explanation as VibeBoard’s.
- `backend/tutorials/youtube.py` uses public search and checks returned videos for public availability and completed uploads. Live results retain YouTube’s relevance order. The curated catalog supplies results when live search is disabled, fails, or returns no usable videos.
- `backend/tutorials/cache.py` keeps a bounded, in-memory cache with six hours of reuse. API failures pause new live requests briefly, and quota failures use a longer cooldown. Video metadata and credentials are absent from SQLite and Git. [YouTube Developer Policies](https://developers.google.com/youtube/terms/developer-policies)

Phase 3 uses existing CLIP tags when available. Generating embeddings is optional for tutorial matching, and the commands above still enable similar images and AI tags. The offline tests also cover tutorial ranking, no-key behavior, cache expiry, invalid IDs, missing results, and YouTube failures.


## Adaptive Home feed

Home’s **Recommended for you** feed ranks gallery images using your selected interests and your activity on artwork with CLIP embeddings. Open **Why this?** on a card to see a selected interest or a specific artwork behind the recommendation. Home search and Explore still browse the catalog.

- `backend/routes/recommendations.py` exposes `GET /api/recommendations?limit=20` and `POST /api/interactions`. Recommendations include an explanation and a relevance score. The displayed order also accounts for novelty and diversity.
- SQLite records impressions, detail views, similar-image clicks, tutorial clicks, likes, unlikes, and saves with the local user ID, image ID, and server timestamp. The migration adds the event table without rewriting existing user data. The first recorded events are actions taken after the upgrade.
- A tile impression requires at least half of the tile to be visible for 700 ms in the active tab. SQLite suppresses repeat impressions of the same image for 30 minutes. Client click events carry a retry-safe UUID. Likes, unlikes, and saves are recorded only when their existing database operation changes state.
- The algorithm uses the most recent signal of each kind per image, weighted by event strength and a 21-day half-life. An unlike cancels the previous like. Impressions only mark an image as seen. Each user vector is the normalized, weighted blend of compatible CLIP image embeddings from the last 120 days.
- The feed blends cosine similarity with selected interests. Interests lead early and when embeddings or usable history are missing. More recent and stronger evidence increases similarity’s share. Re-ranking penalizes near-duplicates and repeated categories. The feed prioritizes images unseen in the last seven days and uses seen images to fill open slots.
- Tune the values in `backend/recommendations/settings.py`. Saves (5) and likes (3) represent deliberate choices. Similar-image clicks (0.8), tutorial clicks (0.7), and detail views (0.4) give the feed weaker signals to learn from. All interaction data stays in the local SQLite database.

### Demonstrate adaptation

1. Generate the CLIP embeddings with the PowerShell command in the CLIP section above.
2. Select **Fashion** in Interests. In a fresh demo profile, those images appear first on Home. Open **Why this?** on a card to see the interest explanation.
3. In **Explore**, find **The forest boardwalk**. Open it, like it, and save it to a moodboard. Close the detail and return to Home.
4. Look for similar references such as **Into the woods** near the top. Its explanation can now reference the save. If you have an established history, repeat with a few related images for a clearer shift. Images you recently saw may appear later because of the novelty rule.

The [recommendation endpoint](http://127.0.0.1:8000/api/recommendations?limit=20) can help compare the feed before and after.

### Evaluation

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.evaluate_recommendations --history simulated --k 5 --seed 42
.\.venv\Scripts\python.exe -m backend.scripts.evaluate_recommendations --history stored --k 5
```

Each user’s events are split chronologically at 70/30. The models use only training events. All models rank the same candidates, excluding artwork the user saw during training. Held-out likes and saves determine relevance. Recall@K measures how many relevant items appear. NDCG@K also rewards placing relevant items higher. For stored runs the category prior is inferred from training positives because historical interest selections had no timestamp.

| Model | Recall@5 | NDCG@5 |
| --- | ---: | ---: |
| Category baseline | 0.0525 | 0.0483 |
| CLIP similarity baseline | 0.0461 | 0.0363 |
| Adaptive | 0.0756 | 0.0693 |

These results use 60 simulated histories, synthetic CLIP-shaped vectors, and a fixed 144-image synthetic catalog. The simulation includes shifts in taste and is a reproducible demonstration of the evaluation pipeline. It does not establish real-user gains. Stored mode uses today’s gallery and reports when there is too little eligible history.

## Tests

The backend tests use temporary databases and mocked CLIP outputs. Once the test dependencies are installed, they run offline without PyTorch or model weights.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-test.txt
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v

cd frontend
npm.cmd run build
```
