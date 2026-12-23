# VibeBoard AI

VibeBoard AI is a local visual discovery app for artists. Browse references, find visually similar images, and organize inspiration into moodboards. The demo user’s interests, likes, and boards persist in SQLite.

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

## Tests

The backend tests use temporary databases and mocked CLIP outputs. Once the test dependencies are installed, they run offline without PyTorch or model weights.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-test.txt
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v

cd frontend
npm.cmd run build
```
