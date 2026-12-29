"""Create the API."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy.exc import SQLAlchemyError

from app.auth import refuse_other_websites
from app.logs import RequestLogMiddleware, configure_logging
from app.routes import auth, documents, extractions, health
from app.services.pipeline import fail_interrupted_documents

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        fail_interrupted_documents()
    except SQLAlchemyError:  # start anyway, so that /ready can report the problem
        logging.getLogger(__name__).exception("database is not reachable at startup")
    yield


app = FastAPI(title="ClauseTrace", lifespan=lifespan, dependencies=[Depends(refuse_other_websites)])
app.add_middleware(RequestLogMiddleware)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(extractions.router)
