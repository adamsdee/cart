from app.api.routes.logistics_reporting import router as logistics_reporting_router
from fastapi import APIRouter

from app.api.routes.auth import router as auth_router
from app.api.routes.zoho_auth import router as zoho_auth_router
from app.api.routes.diagnostics import router as diagnostics_router
from app.api.routes.deliveries import router as deliveries_router
from app.api.routes.delivery_intake import router as delivery_intake_router
from app.api.routes.exports import router as exports_router
from app.api.routes.finance import router as finance_router
from app.api.routes.health import router as health_router
from app.api.routes.ingest import router as ingest_router
from app.api.routes.orders import router as orders_router
from app.api.routes.order_feedback import router as order_feedback_router
from app.api.routes.overview import router as overview_router
from app.api.routes.productivity import router as productivity_router
from app.api.routes.quotes import router as quotes_router
from app.api.routes.resolutions import router as resolutions_router
from app.api.routes.settings import router as settings_router
from app.api.routes.settlements import router as settlements_router
from app.api.routes.storefront import router as storefront_router
from app.api.routes.workspaces import router as workspaces_router

from app.api.routes.bulk_workflow import router as bulk_workflow_router
from app.api.routes.stock_resolutions import router as stock_resolutions_router

from app.api.routes.delivery_evidence import router as delivery_evidence_router

from app.api.routes.logistics_followups import router as logistics_followups_router

from app.api.routes.return_journey import router as return_journey_router

router = APIRouter()
router.include_router(return_journey_router)
router.include_router(logistics_followups_router)
router.include_router(delivery_evidence_router)
router.include_router(bulk_workflow_router)
router.include_router(stock_resolutions_router)
router.include_router(auth_router)
router.include_router(zoho_auth_router)
router.include_router(diagnostics_router)
router.include_router(overview_router)
router.include_router(ingest_router)
router.include_router(orders_router)
router.include_router(order_feedback_router)
router.include_router(productivity_router)
router.include_router(quotes_router)
router.include_router(resolutions_router)
router.include_router(deliveries_router)
router.include_router(delivery_intake_router)
router.include_router(exports_router)
router.include_router(finance_router)
router.include_router(settings_router)
router.include_router(settlements_router)
router.include_router(storefront_router)
router.include_router(workspaces_router)
router.include_router(health_router)

router.include_router(logistics_reporting_router)
