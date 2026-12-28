import argparse
from copy import deepcopy
from pathlib import Path

import numpy as np


def train(data, args):
    import torch
    from torch.nn import functional as F

    from ..two_tower.dataset import build_examples, split_boundaries
    from ..recommendations.training_consent import TRAINING_POLICY
    from ..two_tower.features import FeatureSpec, catalog_signature, image_features
    from ..two_tower.model import TwoTower

    torch.manual_seed(args.seed)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(2)
    validation_at, test_at = split_boundaries(data.histories)
    spec = FeatureSpec.from_catalog(data.images)
    train_users, train_ids = build_examples(data, spec, float("-inf"), validation_at, args.negatives, args.seed)
    val_users, val_ids = build_examples(data, spec, validation_at, test_at, args.negatives, args.seed + 1)
    if len(train_users) < 8 or len(val_users) < 2:
        raise ValueError(f"Insufficient usable history: {len(train_users)} training and {len(val_users)} validation "
                         "examples. Collect more likes and saves or use --history simulated.")

    index = {image["id"]: row for row, image in enumerate(data.images)}
    item_features = torch.from_numpy(np.stack([
        image_features(image, data.embeddings[image["id"]], spec) for image in data.images
    ]))

    def item_indices(ids):
        return torch.tensor([[index[image_id] for image_id in row] for row in ids], dtype=torch.long)

    train_users, val_users = torch.from_numpy(train_users), torch.from_numpy(val_users)
    train_items, val_items = item_indices(train_ids), item_indices(val_ids)
    model = TwoTower(spec)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    temperature = 0.10
    best_loss, best_epoch, best_weights = float("inf"), 0, None
    generator = torch.Generator().manual_seed(args.seed)

    def loss(users, items):
        logits = model(users, item_features[items]) / temperature
        target = torch.zeros(len(users), dtype=torch.long)
        return F.cross_entropy(logits, target)

    for epoch in range(1, args.epochs + 1):
        model.train()
        for batch in torch.randperm(len(train_users), generator=generator).split(args.batch_size):
            optimizer.zero_grad()
            batch_loss = loss(train_users[batch], train_items[batch])
            batch_loss.backward()
            optimizer.step()

        model.eval()
        with torch.inference_mode():
            val_loss = sum(float(loss(val_users[batch], val_items[batch])) * len(batch)
                           for batch in torch.arange(len(val_users)).split(args.batch_size)) / len(val_users)
        print(f"Epoch {epoch:02} validation loss {val_loss:.4f}", flush=True)
        if val_loss < best_loss - 0.0001:
            best_loss, best_epoch, best_weights = val_loss, epoch, deepcopy(model.state_dict())
        if epoch - best_epoch >= args.patience:
            break
    if best_weights is None:
        raise ValueError("Training did not produce a finite validation loss.")
    model.load_state_dict(best_weights)
    training = {
        "source": data.source, "seed": args.seed, "simulated_users": args.simulated_users,
        "negatives": args.negatives, "validation_at": validation_at, "test_at": test_at,
        "train_examples": len(train_users), "validation_examples": len(val_users),
        "best_epoch": best_epoch, "validation_loss": best_loss, "dataset_signature": data.signature,
        "catalog_signature": catalog_signature(data.images, data.embeddings),
        "temperature": temperature, "learning_rate": 0.001, "batch_size": args.batch_size,
        "epochs": args.epochs, "patience": args.patience,
    }
    if data.eligible_only:
        training["training_policy"] = TRAINING_POLICY
        if data.source == "stored":
            training["consenting_users"] = list(data.consenting_users)
    return model, training


def main():
    from ..two_tower.dataset import load_dataset
    from ..two_tower.features import DEFAULT_CHECKPOINT

    parser = argparse.ArgumentParser(description="Train the optional VibeBoard two-tower model on CPU.")
    parser.add_argument("--history", choices=("simulated", "stored"), default="simulated")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--simulated-users", type=int, default=180)
    parser.add_argument("--negatives", type=int, default=6)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--patience", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--output", type=Path, default=DEFAULT_CHECKPOINT)
    args = parser.parse_args()
    if args.seed < 0 or min(args.simulated_users, args.negatives, args.epochs, args.patience, args.batch_size) < 1:
        parser.error("Use a non-negative seed and positive training sizes.")

    try:
        from ..two_tower.model import save_checkpoint

        data = load_dataset(args.history, args.seed, args.simulated_users)
        label = "SIMULATED histories on real CLIP vectors" if data.source == "simulated" else "Stored interaction histories"
        print(f"{label}: {len(data.histories)} users, {len(data.images)} embedded gallery items.", flush=True)
        model, training = train(data, args)
        save_checkpoint(args.output, model, training)
    except (ImportError, OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    print(f"Saved {args.output} after epoch {training['best_epoch']} "
          f"({training['train_examples']} train / {training['validation_examples']} validation examples).")


if __name__ == "__main__":
    main()
