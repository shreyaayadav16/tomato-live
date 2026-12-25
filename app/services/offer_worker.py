
import asyncio
from datetime import datetime, timezone, timedelta

from app.core.database import SessionLocal
from app.models.offer import Offer
from app.models.rider import Rider
from app.services.dispatch_service import create_next_offer


async def offer_worker():
    while True:
        db = SessionLocal()

        try:
            now = datetime.now(timezone.utc)

            # 1. Expire pending offers
            expired_offers = db.query(Offer).filter(
                Offer.status == "PENDING",
                Offer.expires_at <= now
            ).all()

            affected_orders = set()

            for offer in expired_offers:
                offer.status = "EXPIRED"
                affected_orders.add(offer.order_id)

            db.commit()

            # 2. Assign the next rider for expired offers
            for order_id in affected_orders:
                create_next_offer(db, order_id)

            # 3. Mark riders offline after 60 seconds
            cutoff = now - timedelta(seconds=60)

            inactive_riders = db.query(Rider).filter(
                Rider.is_online.is_(True),
                Rider.last_location_at.isnot(None),
                Rider.last_location_at < cutoff
            ).all()

            for rider in inactive_riders:
                rider.is_online = False

            if inactive_riders:
                db.commit()
                print(
                    f"Marked {len(inactive_riders)} inactive riders offline"
                )

        except Exception as error:
            print("Offer worker error:", error)
            db.rollback()

        finally:
            db.close()

        # Run checks every 2 seconds
        await asyncio.sleep(2)
