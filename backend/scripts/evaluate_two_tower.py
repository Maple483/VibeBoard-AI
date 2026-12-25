import argparse
from pathlib import Path

from ..two_tower.dataset import load_dataset
from ..two_tower.evaluation import evaluate
from ..two_tower.features import DEFAULT_CHECKPOINT


def main():
    parser = argparse.ArgumentParser(description="Compare Phase 4 and Phase 5 on the checkpoint's test period.")
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()
    if args.k < 1:
        parser.error("--k must be positive")

    try:
        import torch

        from ..two_tower.model import load_checkpoint

        torch.set_num_threads(2)
        model, training = load_checkpoint(args.checkpoint)
        data = load_dataset(training["source"], training["seed"], training["simulated_users"])
        if data.signature != training["dataset_signature"]:
            raise ValueError("The current dataset differs from the checkpoint's training snapshot. "
                             "Evaluate with the original database snapshot or train a new checkpoint.")
        scores, cases = evaluate(data, model, training["test_at"], args.k)
    except (ImportError, OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")

    label = "SIMULATED histories on real CLIP vectors" if data.source == "simulated" else "Stored interaction histories"
    print(f"{label}: {len(data.images)} items, {len(data.histories)} users, "
          f"{sum(len(events) for events, _ in data.histories)} events.")
    print(f"Chronological 70/15/15 split. Eligible test histories: {cases}/{len(data.histories)}.")
    if not scores:
        print("Insufficient held-out likes or saves for evaluation.")
        return
    print(f'{"Model":20} {"Recall@" + str(args.k):>10} {"NDCG@" + str(args.k):>10} {"Hit rate@" + str(args.k):>11}')
    for name, (recall, ndcg, hit) in scores.items():
        print(f"{name:20} {recall:10.4f} {ndcg:10.4f} {hit:11.4f}")


if __name__ == "__main__":
    main()
