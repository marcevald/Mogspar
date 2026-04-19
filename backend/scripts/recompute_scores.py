"""
Recompute TrickResult.score for all finished rounds using the current
_calculate_score formula. Idempotent — safe to run multiple times.

Use after correcting the Pirat Bridge miss formula
(-2  →  -2*|bid - tricks_won|) to retroactively fix historical rows.

Run inside the backend container:
    docker compose run --rm backend python -m scripts.recompute_scores --dry-run
    docker compose run --rm backend python -m scripts.recompute_scores --apply
"""

import argparse
import sys
from collections import defaultdict

from database import SessionLocal
from models import Bid, Game, Round, TrickResult
from routers.rounds import _calculate_score


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Report changes only")
    group.add_argument("--apply", action="store_true", help="Persist changes")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        changed = 0
        total = 0
        per_variant: dict[str, int] = defaultdict(int)

        rounds = db.query(Round).join(Game).all()
        for rnd in rounds:
            variant = rnd.game.variant
            bids = {b.player_id: b.bid for b in db.query(Bid).filter(Bid.round_id == rnd.id).all()}
            trs = db.query(TrickResult).filter(TrickResult.round_id == rnd.id).all()
            for tr in trs:
                total += 1
                bid = bids.get(tr.player_id)
                if bid is None:
                    print(f"  ! round {rnd.id} player {tr.player_id}: no bid row, skipping")
                    continue
                new_score = _calculate_score(bid, tr.tricks_won, variant)
                if new_score != tr.score:
                    print(
                        f"  round {rnd.id} (game {rnd.game.code}, {variant.value}, c={rnd.cards_per_player}) "
                        f"player={tr.player_id} bid={bid} tricks={tr.tricks_won}: "
                        f"{tr.score} -> {new_score}"
                    )
                    tr.score = new_score
                    changed += 1
                    per_variant[variant.value] += 1

        print(f"\nTotal trick_results scanned: {total}")
        print(f"Changed: {changed}  (by variant: {dict(per_variant)})")

        if args.apply and changed:
            db.commit()
            print("Committed.")
        elif args.dry_run:
            db.rollback()
            print("Dry run — no changes written.")
        else:
            print("Nothing to change.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
