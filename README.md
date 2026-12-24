# VibeBoard AI

VibeBoard AI is a local visual discovery app for artists. Browse references, find visually similar images and related YouTube tutorials, and organize inspiration into moodboards. The demo user’s interests, likes, and boards persist in SQLite.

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

## Tests

The backend tests use temporary databases and mocked CLIP outputs. Once the test dependencies are installed, they run offline without PyTorch or model weights.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-test.txt
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v

cd frontend
npm.cmd run build
```
