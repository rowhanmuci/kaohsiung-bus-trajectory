"""Fine-tune UniTraj for trajectory recovery on the Kaohsiung bus trips (data/processed/trips_hw1.pkl).

Training trips: by default only those meeting HW1's evaluation criteria (`eligible`: inside the study area,
>= 30 fixes, no gap > 90 s, city route); --all-trips uses every cleaned training trip.
Each step draws one sparsity k from {2, 4, 8} for the whole batch; every trip gets a random keep offset (the
first and last fixes always stay visible). Loss on the masked real fixes:
  mse   squared error in the model's normalised coordinates (as in pre-training)
  dist  Euclidean distance in metres (/ 100), the quantity the evaluation's MAE averages
Learning rate: linear warm-up, then cosine decay to 0; gradients are clipped (--clip).
After every epoch the 56 HW1 tuning trips are reconstructed with HW1's masking (offset 0) and the mean MAE (m)
over k = 2, 4, 8 decides early stopping and the saved checkpoint.

  python train.py --name E1 --init pretrained --dt-scale 20    # main run: W_t / 20
  python train.py --name E2 --init pretrained --dt-scale 1     # control: no rescaling
  python train.py --name E3 --init scratch --dt-scale 20       # control: same architecture from scratch
  add --max-train 1000 --epochs 1 for a quick smoke test

Outputs in runs/<name>/: config.json, log.csv (one row per epoch), best.pt (state_dict; takes seconds directly)
"""
import argparse
import json
import math
import pickle
import time

import numpy as np
import pandas as pd
import torch

from common import DATA, KS, RUNS, STD, build_model, keep_mask, make_batch, meters, predict

# metres per normalised unit (lon, lat) at Kaohsiung's latitude
M_PER_UNIT = torch.tensor([STD[0] * 111320 * math.cos(math.radians(22.65)), STD[1] * 110540], dtype=torch.float32)


def evaluate(model, trips, device):
    """MAE (m) of the masked fixes per k on the given trips (HW1's masking)."""
    out = {}
    for k in KS:
        errs = []
        for p, tr in zip(predict(model, trips, k, device), trips):
            drop = ~keep_mask(len(tr["t"]), k)
            errs.append(meters(p[drop], tr["ll"][drop]))
        out[k] = float(np.concatenate(errs).mean())
    return out


def masked_loss(pred, X, W, kind):
    """Loss over the masked real fixes; pred, X [B, 2, L], W [B, L]."""
    if kind == "mse":
        return (((pred - X) ** 2) * W.unsqueeze(1)).sum() / (2 * W.sum())
    d = (pred - X) * M_PER_UNIT.to(X.device).view(1, 2, 1)
    dist = torch.sqrt((d ** 2).sum(1) + 1e-6) / 100.0
    return (dist * W).sum() / W.sum()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--init", choices=["pretrained", "scratch"], default="pretrained")
    ap.add_argument("--dt-scale", type=float, default=20.0, help="interval-embedding weight divided by this")
    ap.add_argument("--loss", choices=["mse", "dist"], default="dist")
    ap.add_argument("--lr", type=float, default=1e-4, help="peak learning rate")
    ap.add_argument("--warmup-epochs", type=float, default=1.0)
    ap.add_argument("--clip", type=float, default=1.0, help="gradient-norm clipping")
    ap.add_argument("--weight-decay", type=float, default=0.01)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--patience", type=int, default=10, help="stop after this many epochs without improvement")
    ap.add_argument("--all-trips", action="store_true", help="train on every cleaned trip, not only eligible ones")
    ap.add_argument("--max-train", type=int, help="use only this many training trips (smoke test)")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    out = RUNS / args.name
    out.mkdir(parents=True, exist_ok=True)
    trips = pickle.load(open(DATA / "trips_hw1.pkl", "rb"))
    train = [t for t in trips if t["split"] == "train" and (args.all_trips or t["eligible"])]
    tune = [t for t in trips if t["split"] == "tune"]
    rng = np.random.default_rng(args.seed)
    np.random.seed(args.seed)  # the encoder shuffles visible tokens with numpy's global RNG
    if args.max_train:
        train = list(rng.choice(np.array(train, dtype=object), args.max_train, replace=False))
    (out / "config.json").write_text(json.dumps({**vars(args), "n_train": len(train)}, indent=2), encoding="utf-8")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = build_model(args.init, args.dt_scale, args.seed).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    steps_per_epoch = math.ceil(len(train) / args.batch)
    warm, total = int(args.warmup_epochs * steps_per_epoch), args.epochs * steps_per_epoch
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: (s + 1) / warm if s < warm else
                                              0.5 * (1 + math.cos(math.pi * (s - warm) / max(1, total - warm))))

    log = []
    mae = evaluate(model, tune, device)
    best, bad = float(np.mean(list(mae.values()))), 0
    log.append({"epoch": 0, "train_loss": np.nan, **{f"tune_MAE_k{k}": v for k, v in mae.items()}, "tune_MAE": best,
                "seconds": 0.0})
    torch.save(model.state_dict(), out / "best.pt")
    print(f"[{args.name}] {len(train):,} training trips; epoch 0 (before training): tune MAE {best:.1f} m "
          + str({k: round(v, 1) for k, v in mae.items()}), flush=True)
    for epoch in range(1, args.epochs + 1):
        model.train()
        t0, losses = time.time(), []
        order = rng.permutation(len(train))
        for i in range(0, len(order), args.batch):
            batch = [train[j] for j in order[i:i + args.batch]]
            X, IV, IDX, W, _ = make_batch(batch, int(rng.choice(KS)), rng)
            X, IV, W = X.to(device), IV.to(device), W.to(device)
            pred, _ = model(X, IV, IDX)
            loss = masked_loss(pred, X, W, args.loss)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), args.clip)
            opt.step()
            sched.step()
            losses.append(loss.item())
        mae = evaluate(model, tune, device)
        score = float(np.mean(list(mae.values())))
        log.append({"epoch": epoch, "train_loss": float(np.mean(losses)), **{f"tune_MAE_k{k}": v for k, v in mae.items()},
                    "tune_MAE": score, "seconds": round(time.time() - t0, 1)})
        pd.DataFrame(log).to_csv(out / "log.csv", index=False)
        improved = score < best
        if improved:
            best, bad = score, 0
            torch.save(model.state_dict(), out / "best.pt")
        else:
            bad += 1
        print(f"[{args.name}] epoch {epoch}: loss {np.mean(losses):.5f}, tune MAE {score:.1f} m "
              + str({k: round(v, 1) for k, v in mae.items()}) + (" *" if improved else ""), flush=True)
        if bad >= args.patience:
            print(f"[{args.name}] early stop: no improvement for {args.patience} epochs", flush=True)
            break
    print(f"[{args.name}] best tune MAE {best:.1f} m -> {out / 'best.pt'}", flush=True)


if __name__ == "__main__":
    main()
