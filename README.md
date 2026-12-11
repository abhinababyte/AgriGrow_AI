# AgriGrow AI — AI-Powered Plant Doctor for Crop Health & Disease Detection

**Built for AI BuildFest 2026** (*Organized by Frontend Arena × Adaption*)  
**Theme:** *Own Your AI – Train a Model That Solves a Real Problem*  
**Track 02 – AI for Agriculture & Sustainability | PS 02: AI-Powered Plant Doctor for Crop Health & Disease Detection**

---

## About the Project

Farmers often struggle to identify crop diseases, pest damage, and nutrient deficiencies early due to limited access to agricultural specialists and language barriers. **AgriGrow AI** is a custom-trained, multimodal Plant Doctor web application designed to help farmers diagnose crop health issues from a leaf photo in seconds and receive clear, actionable guidance in their preferred regional language.

### Key Capabilities
- **Custom-Trained Plant Pathology VLM (Adaption AutoScientist):** Fine-tuned `google/gemma-4-31B-it-VLM` on a stratified 1,200-image plant disease dataset across 38 crop/disease classes, achieving a **`92.98%` win rate** over the base model.
- **Visible Symptom & Nutrient Deficiency Check:** Distinguishes pathogenic leaf diseases from look-alike nutrient deficiencies (such as Nitrogen, Potassium, Magnesium, Iron, or Zinc chlorosis) and provides severity ratings and confidence scores.
- **Actionable IPM Treatment & Prevention:** Recommends practical organic/biological remedies first, followed by safe chemical options with precautions and preventive farming practices grounded via Adaption `file_search` RAG.
- **14-Language Accessibility & Voice Chatbot:** Full UI and AI diagnosis localization across **14 languages** (English, Hindi, Bengali, Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi, Odia, Assamese, Urdu, and Spanish) plus a voice-enabled **Farming Assistant** (`ChatWidget`).

---

## Demo Video

- **YouTube Demo:** https://youtu.be/HnCA393U8IE
- **Google Drive Mirror:** https://drive.google.com/file/d/1dhNgQyLETjCJ1OxLojuYsFGLNFAtwM-T/view?usp=sharing

---

## Adaption Workflow & Trained Assets

| Component | Adaption Tool | Details & Metrics |
| :--- | :--- | :--- |
| **Multimodal Plant Vision Dataset** | **Adaptive Data** | Dataset `0f2d33d3-9912-4c5d-bbfd-67eb648444bc` · `1,200` balanced rows across 38 plant classes adapted with a structured Plant Doctor JSON Blueprint |
| **Agronomy & Nutrient Knowledge Base** | **Invent-a-Dataset** | Dataset `b8c87130-4c9d-426b-ba0e-32eaab9de02c` · `1,000` zero-seed Q&A rows with retrieval indexing (`succeeded`) for `file_search` RAG |
| **Custom Plant Doctor VLM** | **AutoScientist** | Run `d6f9cf22-9635-49ca-baee-06ad64c08e72` · `google/gemma-4-31B-it-VLM` · `2 / 2` iterations · **`92.98%` win rate** |
| **VLM Serving & App Bridge** | **Kaggle/Colab + FastAPI** | 4-bit LoRA checkpoint served via `colab/serve_autoscientist_vlm.ipynb` (`trycloudflare.com`) + `backend/main.py` + Bun/React frontend |

---

## Adaption & Prototype Screenshots

| Adaption Runs Overview | Invented Agronomy Dataset | Adaptive Data (1,200 Rows) |
| :---: | :---: | :---: |
| ![Adaption Runs](screenshots/Screenshot%202026-12-11%20214236.png) | ![Invented Knowledge Base](screenshots/Screenshot%202026-12-11%20214554.png) | ![Adaptive Data](screenshots/Screenshot%202026-12-11%20214622.png) |

| Kaggle GPU Inference Server | Leaf Diagnosis Result | Regional Language + Chatbot |
| :---: | :---: | :---: |
| ![Kaggle Serving](screenshots/Screenshot%202026-12-11%20214443.png) | ![Diagnosis Result](screenshots/Screenshot%202026-12-11%20214312.png) | ![Hindi + Chatbot](screenshots/Screenshot%202026-12-11%20214357.png) |

---

## Setup & Usage

### 1. Configure `.env`
Copy `.env.example` to `.env` and set your `ADAPTION_API_KEY` from [Adaption API Keys](https://adaptionlabs.ai/app/settings?tab=api_keys):

```powershell
Copy-Item .env.example .env
```

### 2. Run the Adaption Data & Training Pipeline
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
2. **Invent & index the agronomy & nutrient-deficiency knowledge base (1,000 rows):**
   ```powershell
   .\.venv\Scripts\python.exe adaption_pipeline\02_invent_agronomy_knowledge.py --estimate-only
   .\.venv\Scripts\python.exe adaption_pipeline\02_invent_agronomy_knowledge.py
   ```
3. **Train the custom Plant Doctor VLM with AutoScientist:**
   ```powershell
   .\.venv\Scripts\python.exe -u adaption_pipeline\03_train_autoscientist.py --max-iterations 2
   ```
   Dataset IDs and your `autoscientist_run_id` are saved automatically to `.adaption_state.json`.

### 3. Serve Your AutoScientist Checkpoint on Kaggle / Colab
1. Open `colab/serve_autoscientist_vlm.ipynb` in **Kaggle** (`Accelerator: GPU T4 x2`, `Internet: On`) or **Google Colab** (`L4` / `A100` GPU).
2. Enter your `ADAPTION_API_KEY` and `AUTOSCIENTIST_RUN_ID`.
3. Copy the printed `https://*.trycloudflare.com` URL into `.env` as `COLAB_MODEL_URL`.

### 4. Run Backend & Frontend Locally
```powershell
# Terminal 1 — FastAPI backend (port 8000)
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Vite React frontend with Bun (port 8080)
bun install
bun run dev
```

Open `http://localhost:8080` (or `http://127.0.0.1:8000`) in your browser.
