"""Train the custom Plant Doctor model with Adaption AutoScientist and download checkpoint."""

from __future__ import annotations

import argparse

from adaption import Adaption

from config import ROOT_DIR, load_state, require_adaption_key, save_state


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch AutoScientist training on Adaption.")
    parser.add_argument(
        "--dataset-id",
        default=None,
        help="Adaption dataset ID (defaults to vision_dataset_id in .adaption_state.json).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="AutoScientist model ID (omit to let AutoScientist auto-select an eligible VLM).",
    )
    parser.add_argument("--max-iterations", type=int, default=3, help="1 to 5 iterations.")
    parser.add_argument("--target-win-rate", type=float, default=0.80)
    parser.add_argument("--no-download", action="store_true", help="Do not download checkpoint archive.")
    args = parser.parse_args()

    require_adaption_key()
    state = load_state()
    dataset_id = args.dataset_id or state.get("vision_dataset_id")
    if not dataset_id:
        raise RuntimeError(
            "No dataset_id provided and vision_dataset_id not found in .adaption_state.json. "
            "Run 01_prepare_plant_vision_dataset.py first or pass --dataset-id."
        )

    client = Adaption()
    print(f"Creating AutoScientist run on dataset={dataset_id} (model={args.model or 'auto'})...")
    create_kwargs = {
        "dataset_id": dataset_id,
        "training_method": "instruction",
        "max_iterations": args.max_iterations,
        "target_win_rate": args.target_win_rate,
    }
    if args.model:
        create_kwargs["model"] = args.model
    run = client.autoscientist.create(**create_kwargs)
    print(f"AutoScientist run created: run_id={run.id} (status={run.status}, model={getattr(run, 'model', args.model)})")
    save_state({"autoscientist_run_id": run.id, "autoscientist_model": getattr(run, "model", args.model)})

    print("Waiting for AutoScientist training loop to finish (this can take hours)...")
    run = client.autoscientist.wait_for_completion(run.id)
    print(
        f"Finished: status={run.status}, iterations={run.iterations_completed}/{run.max_iterations}, "
        f"best_win_rate={run.best_win_rate}"
    )

    if run.status != "succeeded":
        raise RuntimeError(f"AutoScientist failed/stopped with status={run.status}: {run.error}")

    if not args.no_download and run.download_available:
        out_path = ROOT_DIR / "best-checkpoint.tgz"
        print(f"Downloading best checkpoint to {out_path}...")
        with client.autoscientist.with_streaming_response.download(run.id) as resp:
            resp.stream_to_file(str(out_path))
        print("Checkpoint downloaded successfully.")


if __name__ == "__main__":
    main()
