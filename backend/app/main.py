from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.v1 import stamps, meetings, validator, treatment_centers, billing


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stamps.router, prefix=f"{settings.API_V1_PREFIX}/stamps", tags=["stamps"])
app.include_router(meetings.router, prefix=f"{settings.API_V1_PREFIX}/meetings", tags=["meetings"])
app.include_router(validator.router, prefix=f"{settings.API_V1_PREFIX}/validator", tags=["validator"])
app.include_router(
    treatment_centers.router,
    prefix=f"{settings.API_V1_PREFIX}/treatment-centers",
    tags=["treatment-centers"],
)
app.include_router(billing.router, prefix=f"{settings.API_V1_PREFIX}/billing", tags=["billing"])


@app.get("/")
async def root():
    return {"message": "STAMP Protocol API", "version": settings.VERSION}


@app.get("/health")
async def health():
    return {"status": "healthy"}
