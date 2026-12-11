# AgriGrow AI — Plant Doctor (AI BuildFest 2026 | PS 02)

AI-powered crop health & plant disease detection web app built for **AI BuildFest 2026** (*"Own Your AI – Train a Model That Solves a Real Problem"*), combining:
- **Adaption Adaptive Data** (`adaption_pipeline/01_prepare_plant_vision_dataset.py`): Curates a balanced 1,200-row multimodal plant disease dataset across 38 classes from Hugging Face (`image` + `crop` + `condition`) and adapts it (`0f2d33d3-9912-4c5d-bbfd-67eb648444bc`) with structured Plant Doctor JSON diagnoses, visible symptoms, nutrient deficiency checks, and IPM treatments.
- **Adaption Invent-a-Dataset** (`adaption_pipeline/02_invent_agronomy_knowledge.py`): Synthesizes a 1,000-row agronomy & nutrient-deficiency Q&A knowledge base (`b8c87130-4c9d-426b-ba0e-32eaab9de02c`) with retrieval indexing for grounded `file_search` RAG.
- **Adaption AutoScientist** (`adaption_pipeline/03_train_autoscientist.py`): Fine-tunes a custom multimodal Vision-Language Model (`google/gemma-4-31B-it-VLM`, Run ID `d6f9cf22-9635-49ca-baee-06ad64c08e72`) achieving a **`92.98%` win rate** across 2 iterations and exports the best LoRA checkpoint (`best-checkpoint.tgz`).
- **GPU VLM Inference Server** (`colab/serve_autoscientist_vlm.ipynb`): Serves the AutoScientist LoRA checkpoint on Kaggle (`GPU T4 x2`, 30 GB VRAM) or Colab (`L4`/`A100`) with a public Cloudflare Tunnel URL (`COLAB_MODEL_URL`).
- **FastAPI Backend + Multilingual React Frontend**: 14-language UI (`English`, `Hindi`, `Bengali`, `Tamil`, `Telugu`, `Marathi`, `Gujarati`, `Kannada`, `Malayalam`, `Punjabi`, `Odia`, `Assamese`, `Urdu`, `Spanish`), camera/upload leaf scanning, and voice-enabled farming chatbot.

---

## Demo Video

- **YouTube Demo:** https://youtu.be/HnCA393U8IE
- **Google Drive Mirror:** https://drive.google.com/file/d/1dhNgQyLETjCJ1OxLojuYsFGLNFAtwM-T/view?usp=sharing

---

## Adaption & Prototype Screenshots

| Adaption Runs Overview | Invented Agronomy Dataset | Adaptive Data (1,200 Rows) |
| :---: | :---: | :---: |
| ![Adaption Runs](screenshots/Screenshot%202026-12-11%20214236.png) | ![Invented Knowledge Base](screenshots/Screenshot%202026-12-11%20214554.png) | ![Adaptive Data](screenshots/Screenshot%202026-12-11%20214622.png) |

| Kaggle GPU Inference Server | Leaf Diagnosis Result | Regional Language + Chatbot |
| :---: | :---: | :---: |
| ![Kaggle Serving](screenshots/Screenshot%202026-12-11%20214443.png) | ![Diagnosis Result](screenshots/Screenshot%202026-12-11%20214312.png) | ![Hindi + Chatbot](screenshots/Screenshot%202026-12-11%20214357.png) |

---

## Step 1: Configure `.env`

Copy `.env.example` to `.env` and add your Adaption API key from [Adaption API Keys](https://adaptionlabs.ai/app/settings?tab=api_keys):

```powershell
Copy-Item .env.example .env
```

---

## Step 2: Run the Adaption Data & Training Pipeline

Create a Python environment using `uv` (or `py -m venv`):

```powershell
uv venv .venv --python 3.13
uv pip install --python .venv\Scripts\python.exe -r backend\requirements.txt
uv pip install --python .venv\Scripts\python.exe -r adaption_pipeline\requirements.txt
```

1. **Prepare & adapt the multimodal plant leaf dataset (1,200 rows):**
   ```powershell
   .\.venv\Scripts\python.exe adaption_pipeline\01_prepare_plant_vision_dataset.py --estimate-only
   .\.venv\Scripts\python.exe adaption_pipeline\01_prepare_plant_vision_dataset.py --reuse-uploaded
   ```
2. **Invent & index the agronomy & nutrient-deficiency Q&A knowledge base (1,000 rows):**
   ```powershell
   .\.venv\Scripts\python.exe adaption_pipeline\02_invent_agronomy_knowledge.py --estimate-only
   .\.venv\Scripts\python.exe adaption_pipeline\02_invent_agronomy_knowledge.py
   ```
3. **Train the custom Plant Doctor VLM with AutoScientist:**
   ```powershell
   .\.venv\Scripts\python.exe -u adaption_pipeline\03_train_autoscientist.py --max-iterations 2
   ```
   All generated dataset IDs and your `autoscientist_run_id` are saved automatically to `.adaption_state.json`.

---

## Step 3: Serve Your AutoScientist Checkpoint on Kaggle / Colab

1. Open `colab/serve_autoscientist_vlm.ipynb` in **Kaggle** (`Accelerator: GPU T4 x2`, `Internet: On`) or **Google Colab** (`L4` / `A100` GPU).
2. Enter your `ADAPTION_API_KEY` and `AUTOSCIENTIST_RUN_ID`.
3. Copy the printed `https://*.trycloudflare.com` URL into `.env` as `COLAB_MODEL_URL`.

---

## Step 4: Run Backend & Frontend Locally

### Start the FastAPI backend (port 8000)
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

### Start the Vite React frontend with Bun (port 8080)
```powershell
bun install
bun run dev
```

Open `http://localhost:8080` (or `http://127.0.0.1:8000`) in your browser!
