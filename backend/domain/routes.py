from fastapi import APIRouter

from domain import class_routes, patch_routes, session_routes

router=APIRouter()
# Class-level claim routes first so their literal paths win over parameterised
# session routes should the shapes ever overlap.
router.include_router(class_routes.router)
router.include_router(session_routes.router)
router.include_router(patch_routes.router)
