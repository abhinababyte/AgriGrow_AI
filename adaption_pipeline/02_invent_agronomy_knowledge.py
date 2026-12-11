"""Invent a crop-health, nutrient-deficiency, and agronomy Q&A dataset via Adaption.

Uses Adaption's zero-seed `datasets.invent` endpoint to synthesize structured
agricultural advisory data (covering diseases, nutrient deficiencies, soil health,
organic/chemical IPM treatments, and preventive measures), then optionally triggers
retrieval indexing for Adaption `file_search` RAG in the farmer chatbot.
"""

from __future__ import annotations

import argparse

from adaption import Adaption

from config import require_adaption_key, save_state

DATASET_PROMPT = (
    "A practical agricultural science and plant pathology question-answer dataset for "
    "farmers and agronomists. Covers: (1) early visual symptoms of fungal, bacterial, "
    "and viral crop diseases in rice, wheat, tomato, potato, maize, cotton, chilli, "
    "apple, and grape; (2) diagnosing nutrient deficiencies (Nitrogen, Phosphorus, "
    "Potassium, Magnesium, Iron, Zinc, Calcium, Boron) vs infectious diseases; "
    "(3) step-by-step organic/biological treatments first, followed by safe chemical "
    "treatments with dosage precautions; and (4) preventive crop rotation, irrigation, "
    "and soil management practices."
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Invent agronomy knowledge dataset in Adaption.")
    parser.add_argument("--rows", type=int, default=1000, help="Number of Q&A rows to invent.")
    parser.add_argument("--name", default="AgriGrow Plant Doctor Knowledge Base")
    parser.add_argument("--estimate-only", action="store_true")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()

    require_adaption_key()
    client = Adaption()

    estimate = client.datasets.invent(
        dataset_prompt=DATASET_PROMPT,
        rows=args.rows,
        training_type="instruction_dataset",
        estimate=True,
    )
    print(
        f"Estimated credits: {estimate.estimated_credits} | "
        f"Available credits: {estimate.available_credits}"
    )

    if args.estimate_only:
        return

    if not args.yes:
        ans = input(f"Invent {args.rows} agronomy rows? [y/N]: ").strip().lower()
        if ans not in {"y", "yes"}:
            print("Aborted.")
            return

    dataset = client.datasets.invent(
        name=args.name,
        dataset_prompt=DATASET_PROMPT,
        rows=args.rows,
        training_type="instruction_dataset",
    )
    dataset_id = dataset.id
    print(f"Invent job started: dataset_id={dataset_id} (status={dataset.status})")

    record = client.datasets.wait_for_completion(dataset_id)
    print(f"Generated {record.row_count} rows for dataset {dataset_id}")

    try:
        idx = client.datasets.index(
            dataset_id,
            text_columns=["invented_prompt", "invent_completion"],
        )
        print(f"Retrieval indexing triggered: status={idx.status}")
    except Exception as exc:
        print(f"Warning: retrieval indexing skipped ({exc})")

    save_state({"knowledge_dataset_id": dataset_id})
    print(
        f"Saved knowledge_dataset_id={dataset_id} to .adaption_state.json.\n"
        f"Add ADAPTION_KNOWLEDGE_DATASET_ID={dataset_id} to .env for grounded `file_search` answers."
    )


if __name__ == "__main__":
    main()
