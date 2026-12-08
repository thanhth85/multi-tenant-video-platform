"""Shared HTTP validation and error contract for both control-plane APIs."""
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict


class InputModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


def install_contract(app: FastAPI) -> None:
    @app.middleware('http')
    async def request_id(request: Request, call_next):
        request.state.request_id = uuid4().hex
        response = await call_next(request)
        response.headers['X-Request-ID'] = request.state.request_id
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return JSONResponse(status_code=exc.status_code,
            content={'error': {'code': 'http_error', 'message': str(exc.detail)},
                     'request_id': request.state.request_id}, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        fields = [{'field': '.'.join(map(str, error['loc'])),
                   'message': error['msg']} for error in exc.errors()]
        return JSONResponse(status_code=422,
            content={'error': {'code': 'validation_error', 'message': 'Invalid request',
                               'fields': fields}, 'request_id': request.state.request_id})
