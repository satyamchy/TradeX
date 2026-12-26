from fastapi import APIRouter
from controllers.m1_discovery_controller import search, universes, strategies, run, history, profiles, save, forward, stop, status, results, details

router = APIRouter(prefix="/api/v1",tags=["Stock scanner"])
router.get("/stocks/search")(search)
router.get("/scanner/universes")(universes)
router.get("/scanner/strategies")(strategies)
router.post("/scanner/run")(run)
router.get("/scanner/history")(history)
router.get("/scanner/profiles")(profiles)
router.post("/scanner/profiles")(save)
router.post("/scanner/forward-to-analysis")(forward)
router.post("/scanner/{key}/stop")(stop)
router.get("/scanner/{key}/status")(status)
router.get("/scanner/{key}/results")(results)
router.get("/scanner/{key}/results/{symbol}")(details)
