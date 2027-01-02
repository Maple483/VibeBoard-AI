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

The first run requires internet access for the checkpoint and processor files. The model weights are about 605 MB. Hugging Face caches the files for subsequent runs. The API serves the feed and moodboards before generation. Style galleries can load cached CLIP weights on demand for semantic subject search. [CLIP checkpoint](https://huggingface.co/openai/clip-vit-base-patch32/blob/bfc19449bc6f18c54292b85378cbccc3ad91a24e/model.safetensors)

The command processes the local gallery and stores 512-dimensional unit vectors, image fingerprints, the model name and revision, and suggested tags with cosine scores. Rerun it after adding or replacing an asset. Entries that match the file bytes, model revision, and tag prompts are skipped. Individual unreadable files are reported, and a later run can resume from the images already stored.

## Verified watercolor import

Use this Windows PowerShell command from the repository root after installing the CPU CLIP dependencies in **Generate CLIP embeddings and tags**:

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.import_watercolors --limit 100 --embed
```

The command restores the verified batch from stable museum object IDs and can look for more candidates if those records are unavailable or already present from an earlier import. Rerunning skips existing artwork and compatible CLIP embeddings, and repairs missing previews when the original image is available. The rest of the gallery, uploads, likes, moodboards and interaction history stay in the current database. Local previews live in the ignored `frontend/public/photos/imported/` directory. Keep that directory with your SQLite backup.

OpenBrush's published schema contains an image, ID, artist, movement, genre, source filename and generated tags and descriptions. It lacks an authoritative medium, title and collection-record URL. A watercolor tag can describe the appearance of an oil painting or a coloured print. The importer records uncertain candidates in SQLite's `watercolor_review` table for review. The starter batch contains **0 OpenBrush and 100 Met watercolors**. [OpenBrush dataset card and CC0 license](https://huggingface.co/datasets/jaddai/openbrush)

To prioritize independently reviewed OpenBrush examples on a future run, pass `--openbrush-review <file.json>`. Supply a JSON list of visually confirmed matches, each with `row_index`, `openbrush_id`, and `met_object_id`. The importer checks the row ID and artist against the collection record, confirms the Met medium and public-domain status, and reads the OpenBrush image. Existing artwork is deduplicated by collection URL, source ID and image hash. Increase the batch target if it is already full. You can inspect the review table with `SELECT source, source_id, reason, locator FROM watercolor_review ORDER BY source, source_id;`.

The Met import uses public-domain object records, original museum attribution, verified watercolor medium and downloadable image previews. Oil, prints, photographs, and documents such as certificates are excluded from the verified painting batch. A local copy of the official Met Open Access CSV can serve as an optional candidate index with `--met-csv <path>`; the importer still checks each object against the live API. Downloads are rate-limited and resumed from SQLite. [The Met Collection API and Open Access terms](https://metmuseum.github.io/)

### Coverage and gaps

| Style | Existing local gallery after import | Suitable source for more |
| --- | ---: | --- |
| Watercolor | 144 | [The Met Open Access](https://www.metmuseum.org/about-the-met/policies-and-documents/open-access) |
| Sketching | 12 | [Art Institute of Chicago public-domain drawings API](https://api.artic.edu/docs/) |
| Line Art | 2 | [The Met Open Access](https://www.metmuseum.org/about-the-met/policies-and-documents/open-access) · Review pen and ink drawings individually |
| Doodling | 2 | [Google Quick, Draw!](https://github.com/googlecreativelab/quickdraw-dataset) · CC BY 4.0 stroke data, with attribution when rendered |
| Manga | 0 | [Rakuten Kitazawa historical manga on Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Tagosaku_to_Mokube_no_Tokyo_Kenbutsu.jpg) · Verify rights on each page |
| Cartoon | 2 | [Library of Congress American Cartoon Prints rights](https://wwws.loc.gov/rr/print/res/621_cpam.html) |
| Mandala | 1 | [Art Institute of Chicago public-domain collection API](https://api.artic.edu/docs/) · Verify object type and public-domain status |

The small styles use existing, correctly labelled artwork. Manga starts empty. Local totals on a fresh checkout differ if you have earlier museum imports or community uploads.

The new watercolors use the existing CLIP model. Phase 5 compares checkpoint training metadata against the eligible embedded catalog. A checkpoint trained before this import falls back to adaptive ranking until it is retrained. To train and evaluate against the expanded gallery with simulated histories:

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.train_two_tower --history simulated --seed 42 --output models/vibeboard-watercolor.pt
.\.venv\Scripts\python.exe -m backend.scripts.evaluate_two_tower --checkpoint models/vibeboard-watercolor.pt --k 5
$env:VIBEBOARD_MODEL_PATH = "models/vibeboard-watercolor.pt"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
## Visual RAG Art Coach

The Coach covers **Sketching**, **Line Art**, and **Architectural Drawing**. Its starter library has eight technique guides divided into 16 evidence sections. [Original VibeBoard guides](backend/coach/guides.md) and the adapted [Getty Portraits in Line lesson](https://www.getty.edu/education/for_teachers/curricula/portraits/portraits_lesson03.html) are CC BY 4.0. The Getty adaptation credits the J. Paul Getty Museum Education Staff and includes no reproductions. The [Getty activities index](https://www.getty.edu/education/teachers/classroom_resources/tips_tools/index.html) is a browsing reference. Its page does not grant a general open license, so the Coach does not index it. [Getty reuse terms](https://www.getty.edu/legal/terms-of-use/)

The browser crop uses VibeBoard's existing normalized coordinates. The reference projects informed the choice of responsive percentage crops, dedicated text embeddings, and independently optional vision generation. Their code was not copied. React Image Crop is ISC licensed. The document QA repository had no license file or README license grant at the reviewed revision. Lens & Language is MIT licensed. [React Image Crop](https://github.com/dominictobias/react-image-crop) · [Multimodal RAG QA](https://github.com/omarEssam-11/multimodal-rag-qa/tree/c36c26ba9817f6feb54647182f885eda9d4044ad) · [Lens & Language](https://github.com/tuliooassis/multimodal-rag-image-search/blob/bc5190eb91530cc05463882bf4d01ac3318306d6/LICENSE)

From the repository root in Windows PowerShell, run `\.venv\Scripts\python.exe -m backend.scripts.ingest_coach` to build the document index in the configured SQLite database. The first Coach retrieval also builds the default offline index on demand. The default uses normalized hashed text vectors and keyword relevance, filters to the artwork's Coach styles and reranks by medium. To add semantic text retrieval, install the optional dependencies and run the explicit download and ingestion step:

```powershell
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.6,<3"
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-coach.txt
.\.venv\Scripts\python.exe -m backend.scripts.ingest_coach --semantic
```

MiniLM runs on CPU and stores its 384-dimensional text vectors alongside the default text vectors. CLIP remains in its own image/text space. Requests never download MiniLM weights. If the model is unavailable, the offline text index still works. [MiniLM model and Apache-2.0 license](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)

Run `\.venv\Scripts\python.exe -m backend.scripts.evaluate_coach` for the isolated eight-question offline retrieval evaluation. The initial corpus scores Recall@1 **1.000**, Recall@3 **1.000**, and MRR@3 **1.000**. Each test has one expected source. The small hand-authored set checks these guides and does not measure general retrieval or model answer quality.
```mermaid
flowchart LR
    A[Artwork detail and crop selector] --> B[FastAPI coach]
    B --> C[Stored crop and pixel palette]
    B --> D[SQLite text evidence]
    C --> E[Optional vision generation]
    D --> E
    C --> F[Answer and source cards]
    D --> F
    E --> F
    B --> G[Existing YouTube matcher]
```

The Coach validates a selected crop against the stored image, measures its visible pixel colours locally, retrieves licensed technique sections and optionally sends the crop and retrieved context to a vision provider. For ambiguous follow-ups, the preceding question helps guide retrieval. Responses link to source metadata verified by the backend. Optional CLIP crop hints use the existing cache when `VIBEBOARD_COACH_CLIP=1`. The model suggests techniques and materials. Pixel values cannot establish the artist’s exact pigment, graphite grade, or equipment.

The core Coach requires no API key. To add vision-generated answers, add these settings to the backend `.env` and restart FastAPI:

```dotenv
VIBEBOARD_COACH_PROVIDER=openai
VIBEBOARD_COACH_MODEL=gpt-5.4-mini
OPENAI_API_KEY=
```

Set the key in the local file using your key from the [OpenAI API dashboard](https://platform.openai.com/api-keys). When OpenAI is enabled, a submitted question can send the selected crop, gallery metadata, recent questions and cited guide passages to OpenAI. The app does not persist the conversation. Live pricing for the default model is $0.75 per million input tokens and $4.50 per million output tokens at the standard rate when this documentation was verified. Image token usage depends on the crop and model. For example, 2,500 billable input tokens and 600 output tokens cost roughly $0.0046 before taxes or other changes in pricing. [Model and pricing](https://developers.openai.com/api/docs/models/gpt-5.4-mini)

For local vision, install and run Ollama, download a vision model with `ollama pull gemma4`, and set `VIBEBOARD_COACH_PROVIDER=ollama` and `VIBEBOARD_COACH_MODEL=gemma4`. Ollama uses the local server on port 11434 and has no per-request API fee. Expect a model download and CPU or GPU resources appropriate for the selected model. Missing credentials, timeouts and quota errors leave the local references usable. [Ollama vision API](https://docs.ollama.com/capabilities/vision)

Coach routes expose region analysis, questions, technique-specific tutorials and knowledge retrieval. Questions and crops use dedicated POST routes. YouTube matching continues to use the existing consent, query cache, quota handling and curated fallback.
To use the Coach, start the backend and frontend with the PowerShell commands at the top of this README. Open an artwork in **Sketching**, **Line Art**, or **Architectural Drawing** and choose **Ask AI Coach**. Draw, move or resize the box and check the preview. On a building drawing, ask “How do I draw this perspective?” followed by “What about materials?” Ask “What colours are present here?” to check measured swatches. On a sketch, try “Which pencil grades could I use to shade this region?” Select **Clear conversation** to start over with the same crop or **Close coach** to return to the usual detail view.
Run the automated checks from the root folder:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-test.txt
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests
node --test frontend/tests/coachRequest.test.js frontend/tests/regionSelection.test.js frontend/tests/masonry.test.js
npm.cmd --prefix frontend run build
```

## Community artwork and AI autofill

Select **Upload Artwork** to preview a JPG, PNG, or WebP. The upload limit is 8 MiB, with sides from 16 to 4096 pixels and at most 16 megapixels. Choose **Generate AI suggestions** to suggest a title, style, subject, medium, and tags. The fields remain editable, and low-confidence suggestions can be blank. Autofill requires the optional cached CLIP model. The preview and manual fields work before CLIP setup.

Review the metadata, choose a license, confirm you own the artwork or have permission to publish it, and select **Publish artwork**. New work appears in the relevant style gallery. The title, subject and tags are searchable. The preview is re-encoded without embedded metadata and stored with its ownership record in the app database. Back up the SQLite file to retain published files and metadata.

If CLIP is cached, publishing creates a compatible embedding and related AI tags. An upload without a vector can still be opened, searched by metadata, liked, and saved. Run the following to finish pending community embeddings:

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.generate_embeddings --community
```

Embedded uploads can enter recommendations and similar-image results. Phase 4 continues working for catalog changes. Phase 5 uses its existing compatibility check and falls back to adaptive ranking if it needs a new checkpoint.

### My Artwork and training consent

Open **My Artwork** to change metadata, license, or training permission, or delete a publication after confirming. Deletion removes just that artwork and its links and interactions. The app assigns ownership to the local browser profile. An account authentication system is required for public use.

Publishing permission and training consent are separate. Artwork training is off by default, and the separate **My Artwork** consent for recorded interactions is also off by default. Offline training and evaluation use public-domain/CC0 catalog references and uploads explicitly opted in. Stored datasets also exclude interactions from users who have not opted in and interactions on artwork outside the eligible catalog. AI suggestions are retained separately from the published, reviewed metadata. Phase 4 personalization continues to work locally regardless of training consent.

After generating embeddings, train and evaluate a new Phase 5 checkpoint with fixed seed 42. These commands use simulated interactions. They do not use recorded interactions.

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.train_two_tower --history simulated --seed 42 --output models/vibeboard-consent.pt
.\.venv\Scripts\python.exe -m backend.scripts.evaluate_two_tower --checkpoint models/vibeboard-consent.pt --k 5
$env:VIBEBOARD_MODEL_PATH = "models/vibeboard-consent.pt"
```

For stored histories, use `--history stored` after opting in and collecting enough eligible likes and saves over separate time periods. Evaluation verifies the same eligible dataset snapshot. Restart FastAPI in the terminal with the checkpoint environment variable. If catalog embeddings or relevant permissions change, the app falls back safely and you can train a fresh checkpoint. Uploads never start training.

## Local profiles and artwork likes

The first browser to open the upgraded local app claims the existing demo profile, including its saved likes and other data. Other browser profiles get their own local identity when they open VibeBoard. To try a second identity, open the app in a separate browser profile. Keep the original browser's cookie to retain access to its profile. Clearing cookies creates a new profile, while existing data stays in SQLite.

Artwork counts include distinct browser profiles in this installation. Each profile can like an artwork once and can only change its own like. Counts persist in SQLite and are read again when you refresh. This is a local browser identity, with no account login, cross-device sync, or global counts. Keep the app on localhost unless you add real account authentication.

Use **Liked Images** in the navigation to open your own likes after a refresh or restart. You can open details, save the artwork to a moodboard, or unlike it to remove it from this gallery. The page still accepts existing bookmarks ending in `#likes`.

## Similar artwork and moodboard suggestions

Open an artwork to see **Visually similar images** from the existing CLIP embeddings. Use **Find similar details** to open a region selector, then drag to draw or move the rectangle, or resize it at a corner. Arrow keys move the selection or a focused corner. Preview, reset, cancel, or search the region. The selected box maps to the intrinsic pixels of the same stored image shown in the selector. Remote originals are not fetched. Results list matching art styles first, then other styles, and exclude the reference and duplicate assets. The gallery needs embeddings and the local CLIP cache for crop queries. The normal gallery, artwork details, and moodboards run without loading the CLIP model at startup.

Select **Save to moodboard** to see up to three suggestions based on the board name, shared subjects and styles, and CLIP similarity to artwork saved on each board. Explanations identify the matching signals. Metadata can still produce suggestions when vectors are missing, including for empty boards with relevant names. Weak matches and boards that already contain the artwork are excluded from suggestions.

Search **All moodboards** by name to select any other board, or choose **Create new moodboard** to enter a name. Select a board and confirm **Save to selected moodboard**, or confirm **Create and save**. Suggestions alone never save artwork.

## Browse and search by style

Home shows seven horizontal art style tabs in this order: **Watercolor**, **Sketching**, **Line Art**, **Doodling**, **Manga**, **Cartoon**, and **Mandala**. The homepage shows the All artwork gallery beneath the tabs. Choose a style to narrow the gallery, or use the separate **All artwork** control. Search from Home across artwork styles, including legacy styles. Search inside a style keeps the selected filter, and changing tabs keeps the current query. Try **Watercolor** with **river**, **Sketching** with **mountains**, or **Line Art** with **flowers**. Existing gallery links, including `#gallery/architectural-drawing` for the Art Coach, still work.

New users can select several styles and land in their personalized All gallery. All shows the union of the seven named styles. Artwork with multiple styles or exact gallery copies appears once. The gallery identifies copies by shared image URLs or stored fingerprints. Reference photos outside those styles remain available through the existing catalog and artwork features. Change these choices in **Interests**. The additive SQLite migration keeps existing category preferences and activity. Browse and recommendation ranking use current style interests, recent recorded subjects, and CLIP where available. Saved legacy interests stay in SQLite and prior activity still informs recommendations. Likes and saves carry more weight than views. Impressions provide a small novelty adjustment in style galleries. Drawing activity is absent from the ranking because the app does not record it.

Each individual style gallery loads ten artworks at a time. All loads the finite collection in one request and shows an end-of-gallery message. Personalized slots use the existing adaptive or compatible learned ranker, with recorded subjects, style interests, and available CLIP vectors. Discovery slots favor unseen work, unfamiliar and varied subjects, and artwork that is visually distinct from earlier results. All picks come from the selected style.

| Feed positions | Personalized | Discovery |
| --- | ---: | ---: |
| 1-10 | 80% | 20% |
| 11-20 | 60% | 40% |
| 21-30 | 40% | 60% |
| 31 onward | 20% | 80% |

The per-ten quotas are set in `backend/recommendations/settings.py`. Slots are distributed within each block. Small galleries return the available artwork. Interactions inform the next gallery session. The current order remains fixed until the gallery is reopened, changed, or refreshed.

The [gallery API](http://127.0.0.1:8000/api/gallery?style=Sketching) returns artworks and a next cursor when more results are available within an individual style. All returns the full eligible collection with no next cursor. The cursor references the frozen order for the selected style and query. It expires after an hour of inactivity or when the backend restarts. A busy server may evict older sessions. The UI offers a reload if the session expires. Likes update independently of the frozen order.

Typed searches use metadata and cached CLIP semantic matching when available. They keep the style filter and paginate only the matching results. The existing `/api/images` endpoint is still available.

The existing two-tower model remains optional. Style preferences and observed subjects are blended with its scores at serving time. Generate embeddings for the new previews to enable CLIP similarity on them. Adding those vectors changes the embedded catalog signature, so retrain to use the two-tower model on the expanded catalog. Adaptive recommendations work before either step. The paging and mixing update itself requires no retraining or embedding regeneration for an unchanged gallery.

The artwork grid stacks cards in the shortest available column, with compact gaps. It chooses columns from the space available beside the sidebar, preserves natural preview proportions, and recalculates spacing when images load or long titles wrap. Card controls stay in reading order when scrolling and resizing. For the layout unit tests, run `node --test frontend/tests/masonry.test.js` from the repository root.

### Bundled artwork

The 14 additional Wikimedia Commons previews carry original links, artist credits, and licenses in `backend/gallery.json`. Local JPEG previews may be resized. A fresh SQLite gallery has 57 entries under **All**, including reference photos and artwork from earlier releases. Its discovery styles contain 2 Cartoon, 3 Sketching, 2 Doodling, 2 Line Art, 2 Pop Art, 2 Architectural Drawing, and 2 Fashion works. A work can belong to multiple styles. Museum imports can change these counts.

The table below credits the seven previews from the earlier gallery release.

| Artwork and source | Credit | License | Preview |
| --- | --- | --- | --- |
| [Mandala 12 Symmetry](https://commons.wikimedia.org/wiki/File:Mandala_12_Symmetry.jpg) | Nevit Dilmen | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Original |
| [Smiling Face – Indian Woman](https://commons.wikimedia.org/wiki/File:Smiling_face_-_Indian_woman_-_graphite_pencil_sketch.jpg) | PVRMurty1944 | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | Resized |
| [Digital Oil Pastel Drawing of El Capitan](https://commons.wikimedia.org/wiki/File:Digital_Oil_Pastel_Drawing_of_El_Capitan.jpg) | Charles W. Bailey Jr. | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Resized |
| [Bob Figurante (DJ)](https://commons.wikimedia.org/wiki/File:DJ_Bob_Figurante_by_Henrique_Matos_02.jpg) | Henrique José Teixeira Matos | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Resized |
| [Man and Trees, Florida](https://commons.wikimedia.org/wiki/File:Man_and_Trees%2C_Florida_MET_50.130.59.jpg) | John Singer Sargent / The Metropolitan Museum of Art | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | Resized |
| [Waterfall](https://commons.wikimedia.org/wiki/File:WATERFALL.jpg) | OCAMPOSILVA | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Original |
| [Cyberpunk City](https://commons.wikimedia.org/wiki/File:Cyberpunk_city_created_by_Stable_Diffusion.webp) | Stable Diffusion (AI-generated) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | Original |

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
  "artist": "Artist name",
  "license": "CC0 1.0",
  "source_url": "https://example.org/original-artwork",
  "styles": ["Watercolor"],
  "subjects": ["forest"],
  "tags": ["mist", "woodland"]
}
```

Use a unique ID and replace the sample attribution and URL with the artwork’s actual credit, license, and source. Keep the category aligned with the existing interest list. Set the medium to the form of the work, such as Digital Art, Watercolor, Pencil Sketch, Concept Art, or Landscape Painting. Restart the API or rerun the generator to seed the new entry.


## Related tutorials

Open an artwork from a style gallery, recommendations, Liked images, or a moodboard. In **Related tutorials**, review the notice and select **Show tutorials**. The panel appears beside the artwork on desktop and below it on mobile. Try **Digital Oil Pastel Drawing of El Capitan** for mountain lessons or **Bob Figurante (DJ)** for a broader oil pastel technique. **Open on YouTube** opens a specific video in a new tab.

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

- `backend/routes/tutorials.py` reads existing artwork metadata and current CLIP tags. Searches use the artwork’s recorded medium and style along with its subject and technique. The complete query identifies the cached results.
- `backend/tutorials/matching.py` ranks the independent curated catalog using matches in the title and editorial description. It requires the artwork’s medium and a matching subject for exact results. If no exact results exist, it can show up to three same-medium suggestions labeled **Related technique**. Oil pastel, oil paint, and watercolor are separate media.
- `backend/tutorials/youtube.py` uses public search and checks returned videos for public availability and completed uploads. Live results retain YouTube’s relevance order. The curated catalog supplies results when live search is disabled, fails, or returns no usable videos.
- `backend/tutorials/cache.py` keeps a bounded, in-memory cache with six hours of reuse. API failures pause new live requests briefly, and quota failures use a longer cooldown. Video metadata and credentials are absent from SQLite and Git. [YouTube Developer Policies](https://developers.google.com/youtube/terms/developer-policies)

Phase 3 uses existing CLIP tags when available. Generating embeddings is optional for tutorial matching, and the commands above still enable similar images and AI tags. The offline tests also cover tutorial ranking, no-key behavior, cache expiry, invalid IDs, missing results, and YouTube failures.


## Adaptive recommendations

Open `http://localhost:5173/#recommendations` to see the dedicated feed that ranks gallery images using your selected interests and your activity on artwork with CLIP embeddings. The recommendations API includes an explanation for each ranked artwork. Home search and style galleries still browse the catalog.

- `backend/routes/recommendations.py` exposes `GET /api/recommendations?limit=20` and `POST /api/interactions`. Recommendations include an explanation and a relevance score. The displayed order also accounts for novelty and diversity.
- SQLite records impressions, detail views, similar-image clicks, tutorial clicks, likes, unlikes, and saves with the local user ID, image ID, and server timestamp. The migration adds the event table without rewriting existing user data. The first recorded events are actions taken after the upgrade.
- A tile impression requires at least half of the tile to be visible for 700 ms in the active tab. SQLite suppresses repeat impressions of the same image for 30 minutes. Client click events carry a retry-safe UUID. Likes, unlikes, and saves are recorded only when their existing database operation changes state.
- The algorithm uses the most recent signal of each kind per image, weighted by event strength and a 21-day half-life. An unlike cancels the previous like. Impressions only mark an image as seen. Each user vector is the normalized, weighted blend of compatible CLIP image embeddings from the last 120 days.
- The feed blends cosine similarity with selected interests. Interests lead early and when embeddings or usable history are missing. More recent and stronger evidence increases similarity’s share. Re-ranking penalizes near-duplicates and repeated categories. The feed prioritizes images unseen in the last seven days and uses seen images to fill open slots.
- Tune the values in `backend/recommendations/settings.py`. Saves (5) and likes (3) represent deliberate choices. Similar-image clicks (0.8), tutorial clicks (0.7), and detail views (0.4) give the feed weaker signals to learn from. All interaction data stays in the local SQLite database.

### Demonstrate adaptation

1. Generate the CLIP embeddings with the PowerShell command in the CLIP section above.
2. Select **Fashion** in Interests. In a fresh demo profile, these illustrations receive a boost in **Recommended for you**. The recommendation API includes the interest explanation.
3. In **All artwork**, find an embedded artwork in one of your selected styles. Open it, like it, and save it to a moodboard. Close the detail and revisit `#recommendations`.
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


## Two-tower recommendations

```mermaid
flowchart LR
    H["Interests · liked and saved images · recent events"] --> U["User tower · small MLP"]
    I["512-dimensional CLIP vector · category · medium"] --> A["Image tower · small MLP"]
    U --> X["Normalized 32-dimensional vectors"]
    A --> X
    X --> D["Dot product · novelty and diversity re-ranking"]
    D --> F["Learned recommendations"]
    B["Phase 4 adaptive ranker"] --> F
```

The user tower summarizes watched or clicked references, likes, and saves using recent weighted CLIP features and separate liked and saved averages. The feature vector also includes interest indicators and activity counts. There is no user-ID embedding, so the same model can serve a new user once they have liked or saved two distinct embedded artworks in the recent history window. The image tower uses CLIP, category, and medium. The learned score is a normalized-vector dot product scaled into the feed’s score range.

The FastAPI process loads a compatible checkpoint lazily on CPU. It retains the adaptive feed when PyTorch, a checkpoint, compatible embeddings, or sufficient positive history are unavailable. Images without learned scores can fill open slots through the adaptive ranker. The checkpoint contains weights, architecture and feature versions, CLIP model and revision, and training configuration. Use only checkpoints you trust. [PyTorch loading documentation](https://docs.pytorch.org/docs/stable/generated/torch.load.html)

### Train and evaluate on Windows

From the repository root, create a virtual environment if needed, install the CPU dependencies, and generate the gallery embeddings:

```powershell
if (-not (Test-Path .\.venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.6,<3"
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-clip.txt
.\.venv\Scripts\python.exe -m backend.scripts.generate_embeddings
.\.venv\Scripts\python.exe -m backend.scripts.train_two_tower --history simulated --seed 42
.\.venv\Scripts\python.exe -m backend.scripts.evaluate_two_tower --k 5
```

The default output is `models/vibeboard-two-tower.pt`. For stored training, use `--history stored`. Training needs at least 10 compatible gallery embeddings, enough users or interactions across distinct timestamps, and at least eight usable training and two validation examples. One demo user can supply those examples over time. These minimums are enough to run the pipeline. Reliable evaluation requires substantially more independent interaction histories.

- The split places older events in training, the next period in validation, and the newest period in testing, approximately 70/15/15. The target artwork and all equal-time or future actions are removed from each training and validation feature snapshot. Historical interests are inferred from past positives in stored training because saved interests have no change timestamps.
- Likes and saves provide positives. Each target is paired with distinct, randomly sampled candidates the user has not previously interacted with. These are unknown preferences. The sampler uses history available at the target time. Adam optimizes sampled softmax cross-entropy. Early stopping restores the checkpoint with the lowest validation loss.
- All four models rank the same compatible catalog candidates for each test user, excluding images observed before the test cutoff. Every eligible user has unseen held-out positives. Hit Rate@K measures the share of cases with at least one hit. The evaluator checks the catalog and history fingerprint against the checkpoint before reporting results.

| Model | Recall@5 | NDCG@5 | Hit Rate@5 |
| --- | ---: | ---: | ---: |
| Category baseline | 0.4106 | 0.3287 | 0.7430 |
| CLIP baseline | 0.4115 | 0.3382 | 0.7318 |
| Phase 4 adaptive | 0.4460 | 0.3697 | 0.7989 |
| Phase 5 two-tower | 0.3734 | 0.3265 | 0.6872 |

This run used 36 real CLIP vectors and **180 simulated users** with 3,600 events. It produced 1,697 training examples and 452 validation examples, stopped on epoch 9, restored epoch 4, and evaluated 179 eligible test users. Phase 4 scored higher on all three metrics in this run. The synthetic history and fixed catalog demonstrate the pipeline and do not estimate performance for real users or reconstruct historical artwork availability.

### Verify in the browser

Start the backend and frontend using the PowerShell commands under **Start the app**. With the trained checkpoint at its default location, like or save two distinct embedded artworks, such as **The forest boardwalk** and **Somewhere in the mountains**. Open `http://localhost:5173/#recommendations` and look for **Learned recommendations**. A checkpoint trained on simulated histories also shows **Demo model**. The recommendations API includes the ranking mode for each card. A profile with insufficient positive history shows **Adaptive baseline**.

To select a different checkpoint, set `VIBEBOARD_MODEL_PATH` in the backend terminal or the root `.env` before starting FastAPI. Run `evaluate_two_tower --checkpoint <path> --k 5` with the same database snapshot used for training when evaluating a custom path.


## Museum artwork, image viewer, and Likes

Open an artwork to see the full image on the left and scroll through artwork information, tutorials, and similar images on the right. On phones those panels stack vertically. Click the large artwork to open the viewer and use its zoom controls. Close it with **Escape** or the close button. The viewer requests the original image and uses the local preview if the original is unavailable.

**Liked images** uses the existing SQLite likes. Open, save, or unlike a card there. The recommendations feed ranks adaptively, and its endpoint returns scores and explanations for debugging.

Tutorial search uses the subject, medium, style, and technique from artwork metadata and CLIP suggestions. The full search phrase is the cache key. Live results retain YouTube's relative order after relevance filtering. Curated results prioritize precise subject and medium matches. Each list contains up to three distinct relevant videos.

### Import a starter gallery on Windows

From the repository root, with the virtual environment and image dependencies installed:

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.import_artworks --source met --limit 200 --embed
```

Or use the Art Institute of Chicago adapter:

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.import_artworks --source aic --limit 200 --embed
```

For the Cleveland Museum of Art catalog:

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.import_artworks --source cma --limit 79 --embed
```

For a mixed starter gallery, run the Met command with `--limit 121` and the Cleveland command above. Each limit applies to its own museum.

The importer verifies each record's public-domain flag before downloading and stores the artist, medium, category, museum page, and CC0 designation. It paces requests, backs off on quota and transient errors, skips unavailable images, and caps local previews at 1,000 pixels on the longer edge. The Met adapter uses the paginated v1.1 endpoint. [Met Collection API](https://metmuseum.github.io/) · [Art Institute API](https://api.artic.edu/docs/) · [Cleveland Open Access API](https://openaccess-api.clevelandart.org/)

Re-run the same command to resume. The limit is the total number from that museum stored in the current database. Add `--query "portrait"` to use a single subject. The importer skips known museum IDs and duplicate image hashes. Keep `frontend/public/photos/imported/` with the SQLite database when moving the local catalog. Git ignores both.

Generate or update museum embeddings independently:

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.generate_embeddings --source met
```

Use `--source aic` for Chicago artwork or `--source cma` for Cleveland artwork. Omit `--source` to check the whole gallery. Unchanged images with current vectors are skipped.

### Model compatibility after import

CLIP similarity and Phase 4 use the new artwork as soon as its vectors are ready. Phase 5 checks the embedded gallery fingerprint, including image IDs, categories, media, and vectors. Older checkpoint formats and a fingerprint mismatch activate **Adaptive baseline**. Retrain after changing the embedded catalog or its feature metadata:

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.train_two_tower --history simulated --seed 42
.\.venv\Scripts\python.exe -m backend.scripts.evaluate_two_tower --k 5
```

Use `--history stored` when sufficient local interaction data exists. The 36-image benchmark above describes the original catalog. The 236-image benchmark below uses 180 new simulated histories on the expanded catalog, with 179 eligible test histories. The different catalog and histories make the two runs separate demonstrations.

| Model | Recall@5 | NDCG@5 | Hit Rate@5 |
| --- | ---: | ---: | ---: |
| Category baseline | 0.0410 | 0.0335 | 0.1006 |
| CLIP baseline | 0.0400 | 0.0309 | 0.0950 |
| Phase 4 adaptive | 0.0791 | 0.0593 | 0.1899 |
| Phase 5 two-tower | 0.0242 | 0.0232 | 0.0559 |

The adaptive ranker scored highest on this simulation. These results do not estimate performance for real users.

## Tests

The backend tests use temporary databases and mocked CLIP outputs. Install the CPU PyTorch dependencies above to run the tower and checkpoint tests. The rest of the suite runs offline with the base test dependencies.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-test.txt
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v

cd frontend
npm.cmd run build
```
