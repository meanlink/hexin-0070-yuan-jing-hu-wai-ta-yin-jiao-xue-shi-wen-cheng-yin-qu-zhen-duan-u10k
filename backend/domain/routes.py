from fastapi import APIRouter

from domain import patch_routes,session_routes

router=APIRouter()
router.include_router(session_routes.router)
router.include_router(patch_routes.router)
