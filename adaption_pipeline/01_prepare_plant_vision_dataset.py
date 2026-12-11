"""Prepare a stratified multimodal plant disease dataset and run Adaptive Data.

Imports plant leaf images from Hugging Face (no Kaggle credentials required),
packages a balanced Parquet file (>= 1,000 rows so AutoScientist multimodal
training meets its minimum row threshold), uploads it to Adaption, estimates
credit usage, and runs Adaptive Data to generate structured Plant Doctor diagnoses.
"""

from __future__ import annotations

import argparse
import io
import time
from collections import defaultdict
from pathlib import Path

import adaption.lib.upload as adaption_upload
import httpx
import pandas as pd
from adaption import Adaption
from datasets import load_dataset
from PIL import Image

from config import ROOT_DIR, load_state, require_adaption_key, save_state

SEED_PARQUET = ROOT_DIR / "adaption_pipeline" / "plant_vision_seed.parquet"

UNIVERSAL_PROMPT = (
    "Inspect this plant leaf image carefully. Identify visible disease symptoms, "
    "possible nutrient deficiencies or stress indicators, likely condition name, "
    "organic treatment, chemical treatment with safety notes, prevention tips, "
    "and severity. Return ONLY valid JSON with keys: problemName, confidence, "
    "visibleSymptoms, nutrientDeficiencies, cause, organicTreatment, "
    "chemicalTreatment, preventionTips, severity."
)

BLUEPRINT = (
    "You are an expert agricultural pathologist and crop doctor assisting farmers. "
    "Always return strictly valid JSON (no markdown fences) matching this schema: "
    '{"problemName": string, "confidence": number (0-100), '
    '"visibleSymptoms": string, "nutrientDeficiencies": string, '
    '"cause": string, "organicTreatment": string, "chemicalTreatment": string, '
    '"preventionTips": string[], "severity": "low" | "medium" | "high"}. '
    "Use the provided crop and condition context accurately, describe the visible leaf "
    "lesions/spots/chlorosis clearly, mention any look-alike nutrient deficiencies "
    "(such as Nitrogen, Potassium, Magnesium, Iron, or Zinc chlorosis/necrosis) when "
    "relevant, give safe organic remedies first, and keep advice practical and concise."
)


def parse_class_label(raw_label: str) -> tuple[str, str, bool]:
    """Convert labels like 'Tomato___Early_blight' into (crop, condition, is_healthy)."""
    cleaned = raw_label.replace("___", " | ").replace("__", " | ")
    if " | " in cleaned:
        crop, cond = cleaned.split(" | ", 1)
    else:
        parts = cleaned.split("_", 1)
        crop = parts[0]
        cond = parts[1] if len(parts) > 1 else raw_label
    crop = crop.replace("_", " ").strip()
    cond = cond.replace("_", " ").strip()
    is_healthy = "healthy" in cond.lower()
    return crop, cond, is_healthy


def image_to_jpeg_bytes(img: Image.Image, max_size: int = 280, quality: int = 75) -> bytes:
    """Resize an image while preserving aspect ratio and encode as JPEG bytes."""
    rgb = img.convert("RGB")
    rgb.thumbnail((max_size, max_size))
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def build_balanced_parquet(
    hf_dataset: str,
    split: str,
    target_rows: int,
    output_path: Path,
) -> int:
    """Stream/load HF plant dataset and save a class-balanced Parquet file."""
    print(f"Loading Hugging Face dataset '{hf_dataset}' (split={split})...")
    ds = load_dataset(hf_dataset, split=split)

    label_feature = ds.features.get("label") or ds.features.get("labels")
    label_names = getattr(label_feature, "names", None)

    label_col = "label" if "label" in ds.column_names else (
        "labels" if "labels" in ds.column_names else None
    )
    image_col = "image" if "image" in ds.column_names else (
        "img" if "img" in ds.column_names else None
    )
    if not label_col or not image_col:
        raise ValueError(
            f"Unsupported columns {ds.column_names} in {hf_dataset}. "
            "Expected an image column and a label column."
        )

    # Group indices by class for stratified sampling across all plant diseases.
    buckets: dict[int | str, list[int]] = defaultdict(list)
    for idx, val in enumerate(ds[label_col]):
        buckets[val].append(idx)

    num_classes = len(buckets)
    per_class = max(1, (target_rows + num_classes - 1) // num_classes)
    print(f"Found {num_classes} classes. Sampling ~{per_class} images per class...")

    selected_indices: list[int] = []
    for cls_key in sorted(buckets.keys(), key=str):
        indices = buckets[cls_key]
        selected_indices.extend(indices[:per_class])

    selected_indices = selected_indices[:target_rows]
    subset = ds.select(selected_indices)

    rows = []
    for row in subset:
        raw_lbl = row[label_col]
        if label_names and isinstance(raw_lbl, int):
            lbl_str = label_names[raw_lbl]
        else:
            lbl_str = str(raw_lbl)

        crop, condition, is_healthy = parse_class_label(lbl_str)
        problem_name = "Healthy Plant" if is_healthy else f"{crop} - {condition}"
        hint = (
            f"Crop: {crop}. Condition: {condition}. "
            f"Expected problemName: {problem_name}."
        )
        rows.append(
            {
                "image_bytes": image_to_jpeg_bytes(row[image_col]),
                "crop": crop,
                "condition": condition,
                "diagnosis_hint": hint,
            }
        )

    df = pd.DataFrame(rows)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_path, index=False)
    print(f"Saved {len(df)} balanced rows to {output_path}")
    return len(df)


def wait_for_upload(client: Adaption, dataset_id: str) -> int:
    """Poll dataset ingestion until row_count is ready."""
    while True:
        status = client.datasets.get_status(dataset_id)
        if status.status == "failed":
            err = status.error_data
            msg = (err and err.message) or "unknown ingestion error"
            raise RuntimeError(f"Ingestion failed: {msg}")
        if status.row_count is not None:
            print(f"Dataset {dataset_id} ingested ({status.row_count} rows, status={status.status})")
            return status.row_count
        time.sleep(5)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare multimodal plant dataset in Adaption.")
    parser.add_argument(
        "--hf-dataset",
        default="BrandonFors/Plant-Diseases-PlantVillage-Dataset",
        help="Hugging Face plant disease dataset ID.",
    )
    parser.add_argument("--split", default="train")
    parser.add_argument(
        "--rows",
        type=int,
        default=1200,
        help="Number of balanced rows (>= 1000 required for AutoScientist multimodal).",
    )
    parser.add_argument("--skip-build", action="store_true", help="Reuse existing Parquet file.")
    parser.add_argument(
        "--reuse-uploaded",
        action="store_true",
        help="Reuse vision_seed_dataset_id from .adaption_state.json instead of re-uploading.",
    )
    parser.add_argument("--estimate-only", action="store_true", help="Only print Adaption credit estimate.")
    parser.add_argument("--yes", action="store_true", help="Skip interactive confirmation prompt.")
    args = parser.parse_args()

    if args.rows < 1000:
        raise ValueError("AutoScientist multimodal models require at least 1,000 rows.")

    require_adaption_key()
    client = Adaption()

    state = load_state()
    if args.reuse_uploaded and state.get("vision_seed_dataset_id"):
        dataset_id = state["vision_seed_dataset_id"]
        print(f"Reusing uploaded seed dataset: {dataset_id}")
    else:
        if not args.skip_build or not SEED_PARQUET.exists():
            build_balanced_parquet(args.hf_dataset, args.split, args.rows, SEED_PARQUET)

        # Tune S3 upload chunk size and timeout for slower residential uplinks.
        adaption_upload.S3_PUT_TIMEOUT = httpx.Timeout(300.0, connect=30.0)
        adaption_upload.S3_PUT_CHUNK_SIZE = 256 * 1024

        print("Uploading seed Parquet to Adaption...")
        upload = client.datasets.upload_file(str(SEED_PARQUET))
        dataset_id = upload.dataset_id
        wait_for_upload(client, dataset_id)

    column_mapping = {
        "universal_prompt": UNIVERSAL_PROMPT,
        "image": "image_bytes",
        "context": ["crop", "condition", "diagnosis_hint"],
    }
    brand_controls = {
        "length": "concise",
        "blueprint": BLUEPRINT,
    }

    estimate = client.datasets.adapt(
        dataset_id,
        column_mapping=column_mapping,
        brand_controls=brand_controls,
        estimate=True,
    )
    print(f"Estimated credits for Adaptive Data: {estimate.estimated_credits_consumed}")

    if args.estimate_only:
        save_state({"vision_seed_dataset_id": dataset_id})
        return

    if not args.yes:
        ans = input("Proceed with Adaptive Data run? [y/N]: ").strip().lower()
        if ans not in {"y", "yes"}:
            print("Aborted before launching adaptation run.")
            return

    run = client.datasets.adapt(
        dataset_id,
        column_mapping=column_mapping,
        brand_controls=brand_controls,
    )
    print(f"Adaptive Data run started: run_id={run.run_id}, dataset_id={dataset_id}")
    print("Waiting for Adaptive Data completion...")
    client.datasets.wait_for_completion(dataset_id)

    evaluation = client.datasets.get_evaluation(dataset_id)
    if evaluation.quality:
        print(
            f"Quality score: before={evaluation.quality.score_before} -> "
            f"after={evaluation.quality.score_after} "
            f"(+{evaluation.quality.improvement_percent}%)"
        )

    save_state(
        {
            "vision_dataset_id": dataset_id,
            "vision_adapt_run_id": run.run_id,
        }
    )
    print(f"Saved vision_dataset_id={dataset_id} to .adaption_state.json")


if __name__ == "__main__":
    main()
