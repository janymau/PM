"""Detach offers whose catalogue match no longer passes the normaliser (ISS-09).

Run once after a stricter matching rule is released. Detached names go back to the
moderation queue. Dry run by default:

    python -m scripts.recheck_matches [--apply]
"""
from __future__ import annotations

import sys

from sqlalchemy import select

from app.core.sync_db import SyncSession
from app.models import ServiceOffer, UnmatchedQueue
from app.services.ingest import invalidate_cache, load_normalizer
from app.services.normalization import _qualifiers, normalize_string


def main(apply: bool) -> None:
    with SyncSession() as db:
        normalizer = load_normalizer(db)
        detached = 0
        names: set[str] = set()
        for offer in db.scalars(select(ServiceOffer).where(ServiceOffer.service_id.isnot(None))):
            # Only names with a specimen/repeat qualifier are affected by the rule.
            if not _qualifiers(normalize_string(offer.service_name_raw)):
                continue
            match = normalizer.match(offer.service_name_raw)
            if match.matched:
                continue
            detached += 1
            if apply and offer.service_name_raw not in names:
                db.add(UnmatchedQueue(service_name_raw=offer.service_name_raw, source_key="recheck",
                                      suggested_id=match.service_id, match_score=match.score))
            names.add(offer.service_name_raw)
            if apply:
                offer.service_id = None
        if apply:
            db.commit()
            invalidate_cache()
        else:
            db.rollback()
        print(f"{'detached' if apply else 'would detach'}: {detached} offers, {len(names)} names")
        for n in sorted(names):
            print("  ", n)


if __name__ == "__main__":
    main("--apply" in sys.argv[1:])
